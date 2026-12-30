"""Offline adapter and command-line contract tests. No real HTTP requests."""
import contextlib
import hashlib
import io
import json
import os
import runpy
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import Mock, patch

from src import bootstrap, canvas, elastic, replay_itsm, rules
from src.itsm import correlation


@contextlib.contextmanager
def in_directory(path):
    previous = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)


def execute_module(name, *args):
    with patch.object(sys, "argv", [name, *args]), contextlib.redirect_stdout(io.StringIO()) as out:
        runpy.run_module(name, run_name="__main__")
    return out.getvalue()


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def manifest(self, rows):
        raw = self.root / "sample.jsonl"
        raw.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        digest = hashlib.sha256(raw.read_bytes()).hexdigest()
        (self.root / "manifest.json").write_text(json.dumps({raw.name: digest}))
        return elastic.PREFIX + "sample-v" + digest[:12]

    def test_bootstrap_preserves_secrets_and_handles_chmod_failure(self):
        path = self.root / ".env"
        with patch("src.bootstrap.os.chmod", side_effect=OSError("unsupported")):
            self.assertTrue(bootstrap.create(path))
        first = path.read_text()
        self.assertFalse(bootstrap.create(path))
        self.assertEqual(path.read_text(), first)
        values = dict(line.split("=", 1) for line in first.splitlines())
        self.assertEqual(len(values["ELASTIC_PASSWORD"]), 48)
        self.assertNotEqual(values["ELASTIC_PASSWORD"], values["KIBANA_PASSWORD"])
        with in_directory(self.root), patch.dict(os.environ, {}, clear=False):
            self.assertIn("já existe", execute_module("src.bootstrap"))

    def test_env_precedence_and_missing_password(self):
        envfile = self.root / ".env"
        envfile.write_text("# comment\n\nELASTIC_PASSWORD=local-demo\nSTACK_VERSION=9.6.0\n")
        with patch.dict(os.environ, {"ELASTIC_PASSWORD": "override"}, clear=True):
            self.assertEqual(elastic.env(envfile), {"ELASTIC_PASSWORD":"override","STACK_VERSION":"9.6.0"})
        with patch.dict(os.environ, {}, clear=True), in_directory(self.root):
            envfile.unlink()
            with self.assertRaisesRegex(ValueError, "bootstrap"):
                elastic.Client()

    def test_http_request_and_error_handling(self):
        client = elastic.Client(password="synthetic-only")
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = b'{"acknowledged": true}'
        with patch("urllib.request.urlopen", return_value=response) as http:
            self.assertTrue(client.call("POST", "/_bulk", b"{}\n", ndjson=True)["acknowledged"])
            sent = http.call_args.args[0]
            self.assertEqual(sent.full_url, "http://127.0.0.1:9200/_bulk")
            self.assertEqual(sent.get_header("Content-type"), "application/x-ndjson")
            self.assertEqual(sent.data, b"{}\n")
        err = urllib.error.HTTPError("http://localhost", 404, "not found", {}, io.BytesIO(b"missing"))
        with patch("urllib.request.urlopen", side_effect=err):
            self.assertIsNone(client.call("GET", "/missing", not_found=True))
        err = urllib.error.HTTPError("http://localhost", 500, "error", {}, io.BytesIO(b"failed"))
        with patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaisesRegex(RuntimeError, "HTTP 500 failed"):
                client.call("GET", "/broken")

    def test_invalid_manifest(self):
        self.manifest([{"id": 1}])
        (self.root / "sample.jsonl").write_text("changed")
        with self.assertRaisesRegex(ValueError, "Manifesto inválido"):
            elastic.verify_manifest(self.root)

    def test_snapshot_new_and_idempotent_alias(self):
        rows = [{"id":1}, {"id":2}]
        physical = self.manifest(rows)
        alias = elastic.PREFIX + "sample"
        client = Mock()
        client.call.side_effect = [
            {"cluster_name":"ifmg-reliability-lab"}, None, {"acknowledged": True},
            {"errors":False}, {}, {"count":2}, {"old-index":{}}, {"acknowledged":True}
        ]
        self.assertEqual(elastic.load(client, self.root), {alias:2})
        action = client.call.call_args.args
        self.assertEqual(action, ("POST", "/_aliases", {"actions":[
            {"remove":{"index":"old-index", "alias":alias}},
            {"add":{"index":physical, "alias":alias}}]}))
        client.reset_mock()
        client.call.side_effect = [
            {"cluster_name":"ifmg-reliability-lab"},
            {physical: {"mappings":elastic.mapping(rows)}},
            {"errors":False}, {}, {"count":2}, {physical:{}}
        ]
        self.assertEqual(elastic.load(client,self.root), {alias:2})
        self.assertNotIn("/_aliases", [x.args[1] for x in client.call.call_args_list])

    def test_snapshot_rejects_wrong_mapping_bulk_and_count(self):
        rows = [{"id":1}]
        physical = self.manifest(rows)
        prefix = [{"cluster_name":"ifmg-reliability-lab"}]
        for responses, message in [
            ([{physical:{"mappings":{"properties":{"id":{"type":"keyword"}}}}}], "Mapping"),
            ([None, {}, {"errors":True}], "Falha bulk"),
            ([None, {}, {"errors":False}, {}, {"count":0}], "Contagem incompatível")
        ]:
            with self.subTest(message=message):
                client = Mock()
                client.call.side_effect = prefix + responses
                with self.assertRaisesRegex(RuntimeError,message):
                    elastic.load(client,self.root)
                self.assertNotIn("/_aliases",[c.args[1] for c in client.call.call_args_list])

    def test_sql_query_contract(self):
        client = Mock()
        client.call.return_value = {"columns":[{"name":"v"}],"rows":[[1],[2]]}
        self.assertEqual(elastic.check_queries(client,{"q":"SELECT 1"}),{"q":2})
        for result, message in [({"cursor":"more"}, "limite"), ({}, "Sem colunas")]:
            client.call.return_value = result
            with self.assertRaisesRegex(RuntimeError,message):
                elastic.check_queries(client,{"q":"SELECT 1"})

    def test_elastic_cli_verify_only_and_full(self):
        self.manifest([{"id":1}])
        (self.root/"kibana").mkdir()
        (self.root/"kibana/consultas.json").write_text('{"q":"SELECT 1"}')
        def answer(req, timeout):
            path = req.full_url.split(":9200",1)[1]
            if path == "/":
                data = {"cluster_name":"ifmg-reliability-lab"}
            elif path == "/_sql":
                data = {"columns":[{"name":"v"}],"rows":[[1]]}
            elif path.endswith("/_count"):
                data = {"count":1}
            elif req.get_method()=="GET":
                raise urllib.error.HTTPError(req.full_url,404,"missing",{},io.BytesIO(b""))
            else:
                data = {"acknowledged":True}
            return contextlib.nullcontext(io.BytesIO(json.dumps(data).encode()))
        with in_directory(self.root), patch.dict(os.environ,{"ELASTIC_PASSWORD":"synthetic-only"}), patch("urllib.request.urlopen",side_effect=answer):
            self.assertIn('"q": 1',execute_module("src.elastic","--verify-only"))
            self.assertIn('"ifmg-reliability-sample": 1',execute_module("src.elastic","--output",str(self.root)))

    def test_canvas_panel_composition(self):
        page = {"id":"test-page","elements":[]}
        table = ("test-table","Tabela","sample","SELECT 1 AS v FROM @INDEX")
        chart = ("test-chart","Gráfico","sample","SELECT 1 AS v FROM @INDEX","v","v")
        with patch.dict(canvas.Q, {}, clear=True):
            canvas.panel_table_chart(page, table, chart)
            self.assertEqual(set(canvas.Q), {"test-table","test-chart"})
        self.assertEqual(len(page["elements"]),4)
        self.assertEqual([e["position"]["left"] for e in page["elements"]],[32,32,962,962])
        self.assertIn("table paginate=true",page["elements"][1]["expression"])
        self.assertIn("pointseries",page["elements"][3]["expression"])

    def test_replay_paging_and_wrong_cluster(self):
        client=Mock()
        client.call.side_effect=[{"cluster_name":"ifmg-reliability-lab"},
            {"columns":[{"name":"run_id"}],"rows":[["r1"]],"cursor":"next"}, {"rows":[["r2"]]}]
        self.assertEqual(replay_itsm.from_elastic(client,"runs",["run_id"]),[{"run_id":"r1"},{"run_id":"r2"}])
        client.call.side_effect=None
        client.call.return_value={"cluster_name":"other"}
        with self.assertRaisesRegex(RuntimeError,"fora do laboratório"):
            replay_itsm.from_elastic(client,"runs",["run_id"])

    def test_replay_cli_file_and_elastic(self):
        run={"run_id":"demo-1","final_status":"SUCCESS","validation_pass":1}
        alarm={"alert_id":correlation("demo-1","FALHA_EXECUCAO"),"run_id":"demo-1",
               "pipeline_id":"synthetic","domain":"demo","system":"Gold",
               "signal":"FALHA_EXECUCAO","severity":"ALTA","state":"RECUPERADO"}
        generated=self.root/"generated";generated.mkdir()
        for name,row in (("alarms",alarm),("runs",run)):
            (generated/(name+".jsonl")).write_text(json.dumps(row)+"\n")
        client=Mock()
        def sql(method,path,payload=None):
            if path=="/":return {"cluster_name":"ifmg-reliability-lab"}
            row=alarm if "alarms" in payload["query"] else run
            return {"columns":[{"name":key} for key in row],"rows":[list(row.values())]}
        client.call.side_effect=sql
        with in_directory(self.root):
            first=json.loads(execute_module("src.replay_itsm","--db","generated/file.sqlite"))
            self.assertEqual(first["novas_resolucoes"],1)
            with patch("src.elastic.Client",return_value=client):
                second=json.loads(execute_module("src.replay_itsm","--source","elastic","--db","generated/http.sqlite"))
            self.assertEqual(first,second)

    def test_rule_install_guard_idempotence_and_id_check(self):
        es=Mock();kb=Mock()
        es.call.return_value={"cluster_name":"other"}
        with patch("src.rules.Client",return_value=es):
            with self.assertRaises(AssertionError):rules.install(rules.build())
        es.call.return_value={"cluster_name":"ifmg-reliability-lab"}
        one={"sample":next(iter(rules.build().values()))}
        def kb_response(method,path,payload=None,**kwargs):
            if method=="GET":return None
            self.assertEqual(payload["actions"],[])
            return {"id":path.rsplit("/",1)[1]}
        kb.call.side_effect=kb_response
        with patch("src.rules.Client",side_effect=[es,kb]):
            rules.install(one)
        kb.call.side_effect=None
        kb.call.return_value={"id":"existing"}
        with patch("src.rules.Client",side_effect=[es,kb]):
            rules.install(one)
        kb.call.side_effect=[None,{"id":"wrong"}]
        with patch("src.rules.Client",side_effect=[es,kb]):
            with self.assertRaisesRegex(RuntimeError,"não confirmou"):
                rules.install(one)

    def test_rules_cli_local_only(self):
        es=Mock();kb=Mock()
        es.call.return_value={"cluster_name":"ifmg-reliability-lab"}
        kb.call.return_value={"id":"existing"}
        with in_directory(self.root), patch("src.elastic.Client",side_effect=[es,kb]):
            output=execute_module("src.rules","--apply-local")
        self.assertIn("7 regras",output)
        self.assertEqual(len(list((self.root/"kibana/regras").glob("*.json"))),7)
        self.assertTrue(all(c.args[0]=="GET" for c in kb.call.call_args_list))

    def test_lab_noncanonical_does_not_claim_reference_tests(self):
        with patch("subprocess.run") as child:
            output=execute_module("src.lab","--as-of","2027-01-01")
        self.assertIn("Cenário alternativo",output)
        self.assertEqual(len(child.call_args_list),5)
        self.assertFalse(any("unittest" in c.args[0] for c in child.call_args_list))
        with patch("subprocess.run") as child:
            execute_module("src.lab")
        self.assertEqual(len(child.call_args_list),6)
        self.assertIn("unittest",child.call_args_list[-1].args[0])


if __name__ == "__main__":
    unittest.main()
