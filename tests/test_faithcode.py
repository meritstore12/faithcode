"""FaithCode test suite (stdlib unittest). Run: python -m unittest discover -s tests -v"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
import zipfile
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from faithcode import data_analysis, generators, memory_styles, research, scheduler
from faithcode.app import App
from faithcode.artifacts import ArtifactStore, extract_artifacts
from faithcode.context import expand_mentions
from faithcode.extensions import discover_skills, skill_prompt
from faithcode.mcp import MCPManager
from faithcode.projects import ProjectStore
from faithcode.providers import DemoProvider, ProviderError
from faithcode.tools import ToolContext, execute_tool
from faithcode.usage import FallbackProvider, UsageTracker
from faithcode.webui import make_server

REPO = Path(__file__).resolve().parent.parent


class FaithCodeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self._old_home = os.environ.get("FAITHCODE_HOME")
        os.environ["FAITHCODE_HOME"] = str(self.root / "home")

    def tearDown(self):
        self.tmp.cleanup()
        if self._old_home is None:
            os.environ.pop("FAITHCODE_HOME", None)
        else:
            os.environ["FAITHCODE_HOME"] = self._old_home

    def app(self, mode="auto"):
        return App(root=self.root, provider="demo", permission_mode=mode)

    # ------------------------------------------------------------ agent loop
    def test_demo_tool_loop_creates_and_edits_file(self):
        app = self.app()
        app.chat("create file hello.txt with content Hello Faith")
        self.assertEqual((self.root / "hello.txt").read_text(), "Hello Faith\n")
        app.chat("replace Faith with World in hello.txt")
        self.assertEqual((self.root / "hello.txt").read_text(), "Hello World\n")
        app.close()

    def test_plan_mode_blocks_writes(self):
        app = self.app(mode="plan")
        result = app.chat("create file nope.txt with content x")
        self.assertFalse((self.root / "nope.txt").exists())
        self.assertIn("Plan mode", result)
        app.close()

    def test_ask_mode_denial_blocks_write(self):
        app = App(root=self.root, provider="demo", permission_mode="ask",
                  approval=lambda tool, args, preview: False)
        app.chat("create file nope.txt with content x")
        self.assertFalse((self.root / "nope.txt").exists())
        app.close()

    def test_dangerous_command_blocked_even_in_auto(self):
        ctx = ToolContext(self.root)
        app = self.app()
        result = app.agent._execute("bash", {"command": "rm -rf /"})
        self.assertIn("denylist", result)
        app.close()

    def test_path_safety(self):
        ctx = ToolContext(self.root)
        result = execute_tool(ctx, "read_file", {"path": "../outside.txt"})
        self.assertIn("outside the project root", result)

    def test_grep_and_glob(self):
        (self.root / "a.py").write_text("def needle():\n    pass\n")
        (self.root / "b.txt").write_text("nothing here\n")
        ctx = ToolContext(self.root)
        self.assertIn("a.py:1", execute_tool(ctx, "grep", {"pattern": "needle"}))
        self.assertIn("a.py", execute_tool(ctx, "glob", {"pattern": "*.py"}))
        self.assertNotIn("b.txt", execute_tool(ctx, "glob", {"pattern": "*.py"}))

    def test_at_file_mention(self):
        (self.root / "notes.md").write_text("secret sauce recipe")
        expanded = expand_mentions("explain @notes.md please", self.root)
        self.assertIn("secret sauce recipe", expanded)

    def test_background_bash(self):
        ctx = ToolContext(self.root)
        out = execute_tool(ctx, "bash", {"command": "echo bg-hello",
                                         "run_in_background": True})
        self.assertIn("background task 1", out)
        import time
        for _ in range(50):
            status = ctx.background.status("1")
            if not status["running"]:
                break
            time.sleep(0.1)
        self.assertIn("bg-hello", ctx.background.status("1")["output"])

    # ------------------------------------------------------ checkpoints etc.
    def test_checkpoint_and_rewind(self):
        app = self.app()
        (self.root / "f.txt").write_text("original\n")
        out, _ = app.slash("/checkpoint before-edit")
        self.assertIn("Checkpoint", out)
        app.chat("replace original with changed in f.txt")
        self.assertEqual((self.root / "f.txt").read_text(), "changed\n")
        out, _ = app.slash("/rewind")
        self.assertIn("Rewound", out)
        self.assertEqual((self.root / "f.txt").read_text(), "original\n")
        app.close()

    def test_session_resume(self):
        app = self.app()
        app.chat("create file s.txt with content hi")
        session_id = app.session_id
        app.close()
        app2 = self.app()
        data = app2.resume(session_id)
        self.assertIsNotNone(data)
        self.assertTrue(any("s.txt" in str(m.get("content"))
                            for m in app2.agent.messages))
        app2.close()

    def test_hooks_block_tool(self):
        settings = self.root / ".faithcode"
        settings.mkdir()
        (settings / "settings.json").write_text(json.dumps(
            {"hooks": {"PreToolUse": [{"command": "echo blocked-by-hook >&2; exit 1"}]}}))
        app = self.app()
        result = app.chat("create file hooked.txt with content x")
        self.assertFalse((self.root / "hooked.txt").exists())
        self.assertIn("blocked-by-hook", result)
        app.close()

    def test_skills_discovery_and_invocation(self):
        skills = discover_skills(self.root)
        for name in ("code-review", "fix-tests", "explain-codebase", "science"):
            self.assertIn(name, skills)
        prompt = skill_prompt(skills["code-review"], "the auth module")
        self.assertIn("severity", prompt)
        self.assertIn("the auth module", prompt)
        # Project skill overrides / is discovered
        folder = self.root / ".faithcode" / "skills" / "mine"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text(
            "---\nname: mine\ndescription: my skill\n---\nDo the thing.\n")
        self.assertIn("mine", discover_skills(self.root))
        app = self.app()
        out, _ = app.slash("/skills")
        self.assertIn("/code-review", out)
        app.close()

    def test_subagent(self):
        app = self.app()
        (self.root / "x.txt").write_text("x")
        out, _ = app.slash("/agent explorer list files")
        self.assertIn("explorer subagent", out)
        self.assertIn("x.txt", out)
        app.close()

    def test_mcp_example_server(self):
        (self.root / ".mcp.json").write_text(json.dumps({"mcpServers": {
            "echo": {"command": sys.executable,
                     "args": [str(REPO / "examples" / "mcp_echo_server.py")]},
            "missing": {"command": "definitely-not-a-real-command-xyz"}}}))
        manager = MCPManager(self.root)
        defs = manager.tool_definitions()
        names = [d["function"]["name"] for d in defs]
        self.assertIn("mcp__echo__echo", names)
        self.assertIn("mcp__echo__add", names)
        self.assertEqual(manager.call("mcp__echo__echo", {"text": "hi"}), "hi")
        self.assertEqual(manager.call("mcp__echo__add", {"a": 2, "b": 3}), "5.0")
        self.assertIn("unavailable", manager.describe())  # graceful failure
        manager.close()

    def test_headless_json_cli(self):
        env = dict(os.environ, PYTHONPATH=str(REPO))
        proc = subprocess.run(
            [sys.executable, "-m", "faithcode", "--provider", "demo",
             "--permission-mode", "auto", "--json",
             "-p", "create file cli.txt with content from-cli"],
            cwd=self.root, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["provider"], "demo")
        self.assertTrue(data["tool_calls"])
        self.assertEqual((self.root / "cli.txt").read_text(), "from-cli\n")

    def test_init_creates_faithcode_md(self):
        (self.root / "main.py").write_text("print('hi')\n")
        app = self.app()
        out, _ = app.slash("/init")
        self.assertIn("Created", out)
        self.assertIn("main.py", (self.root / "FAITHCODE.md").read_text())
        app.close()

    # --------------------------------------------------------- Pro features
    def test_projects_lifecycle_and_sharing(self):
        store = ProjectStore(self.root)
        meta = store.create("My Project", "Always answer in Yoruba examples.")
        (self.root / ".faithcode" / "projects" / meta["slug"]
         / "knowledge" / "facts.md").write_text("The capital fact.")
        store.set_active(meta["slug"])
        context = store.context_text()
        self.assertIn("Yoruba", context)
        self.assertIn("capital fact", context)
        zip_path = store.export_zip(meta["slug"], self.root / "share.zip")
        self.assertTrue(zipfile.is_zipfile(zip_path))
        store.delete(meta["slug"])
        self.assertEqual(store.list(), [])
        slug = store.import_zip(zip_path)
        self.assertEqual(slug, meta["slug"])
        self.assertIsNotNone(store.get(slug))

    def test_artifacts_versioning_and_extraction(self):
        store = ArtifactStore(self.root)
        text = ('Here you go:\n```artifact:html title="Landing"\n'
                "<h1>Hi</h1>\n```\ndone")
        clean, saved = extract_artifacts(text, store)
        self.assertEqual(saved[0]["version"], 1)
        self.assertIn("artifact saved", clean)
        again = store.save("Landing", "html", "<h1>v2</h1>")
        self.assertEqual(again["version"], 2)
        self.assertIn("v2", store.read("landing")["content"])
        self.assertIn("Hi", store.read("landing", version=1)["content"])

    def test_generators_produce_valid_files(self):
        doc = generators.create_document(self.root / "doc.md", "Title", "Body text")
        self.assertIn("# Title", Path(doc).read_text())
        csv_path = generators.create_sheet(
            self.root / "s.csv", [["name", "score"], ["Ada", 10]])
        self.assertIn("Ada,10", Path(csv_path).read_text())
        xlsx = generators.create_sheet(
            self.root / "s.xlsx", [["name", "score"], ["Ada", 10], ["Bo", 7]])
        with zipfile.ZipFile(xlsx) as z:
            self.assertIn("xl/worksheets/sheet1.xml", z.namelist())
            ElementTree.fromstring(z.read("xl/worksheets/sheet1.xml"))
            ElementTree.fromstring(z.read("xl/workbook.xml"))
        pptx = generators.create_slides(
            self.root / "deck.pptx", "Deck",
            [{"title": "One", "bullets": ["a", "b"]},
             {"title": "Two", "bullets": ["c"]}])
        with zipfile.ZipFile(pptx) as z:
            self.assertIn("ppt/slides/slide2.xml", z.namelist())
            ElementTree.fromstring(z.read("ppt/presentation.xml"))
            ElementTree.fromstring(z.read("ppt/slides/slide1.xml"))
        html_deck = generators.create_slides(
            self.root / "deck.html", "Deck", [{"title": "One", "bullets": ["a"]}])
        self.assertIn("<section>", Path(html_deck).read_text())
        svg = generators.create_design(self.root / "mock.svg", "Mock", "hello")
        ElementTree.fromstring(Path(svg).read_text())
        board = generators.create_whiteboard(self.root / "board.html", "Board", ["idea"])
        self.assertIn("<canvas", Path(board).read_text())

    def test_data_analysis_and_science(self):
        data = self.root / "sales.csv"
        data.write_text("city,amount\nLagos,10\nLagos,20\nAbuja,30\n")
        result = data_analysis.analyze(data, group_by="city")
        self.assertEqual(result["rows"], 3)
        self.assertEqual(result["columns"]["amount"]["mean"], 20.0)
        self.assertEqual(result["groups"]["Lagos"], 2)
        svg = data_analysis.svg_bar_chart("Means", ["amount"], [20])
        ElementTree.fromstring(svg)
        self.assertAlmostEqual(data_analysis.convert_units(1, "km", "m"), 1000)
        self.assertAlmostEqual(data_analysis.convert_units(100, "c", "f"), 212)
        stats = data_analysis.basic_stats([1, 2, 3])
        self.assertEqual(stats["mean"], 2)

    def test_duet_with_demo(self):
        out = research.duet("Write a haiku about Lagos",
                            DemoProvider(), DemoProvider())
        self.assertIn("## Draft", out)
        self.assertIn("## Critique", out)
        self.assertIn("## Revised", out)

    def test_research_offline_degrades_honestly(self):
        report = research.research(
            "obscure topic", DemoProvider(), self.root,
            fetch=lambda ctx, name, args: "Error: offline",
            search=lambda q, limit=5: [])
        self.assertIn("UNVERIFIED", report.upper())
        self.assertNotIn("## Sources", report)

    def test_research_cites_only_fetched(self):
        report = research.research(
            "topic", DemoProvider(), self.root,
            fetch=lambda ctx, name, args: "Fetched facts about the topic.",
            search=lambda q, limit=5: ["https://example.org/facts"])
        self.assertIn("https://example.org/facts", report)

    def test_scheduler_persistence_and_due_execution(self):
        store = scheduler.ScheduleStore(self.root)
        item = store.add("list files", every=3600)
        # Force it due, then run through a fresh store (persistence).
        items = store.list()
        items[0]["next_run"] = 0
        store._save(items)
        done = scheduler.run_due(self.root, lambda prompt: f"ran: {prompt}")
        self.assertEqual(len(done), 1)
        self.assertIn("ran: list files", Path(done[0][1]).read_text())
        reloaded = scheduler.ScheduleStore(self.root).list()
        self.assertEqual(reloaded[0]["runs"], 1)
        self.assertGreater(reloaded[0]["next_run"], 0)  # rescheduled
        self.assertEqual(scheduler.parse_every("2h"), 7200)

    def test_handoff_roundtrip(self):
        hid, path = scheduler.create_handoff(self.root, "Fix the login bug")
        self.assertTrue(Path(path).exists())
        items = scheduler.list_handoffs(self.root)
        self.assertEqual(items[0]["status"], "open")
        text = scheduler.claim_handoff(self.root, hid)
        self.assertIn("Fix the login bug", text)
        self.assertEqual(scheduler.list_handoffs(self.root)[0]["status"], "claimed")

    def test_memory_and_styles(self):
        memory_styles.remember("Faith prefers concise answers")
        self.assertIn("concise", memory_styles.read_memory())
        self.assertIn("concise", memory_styles.style_text("concise"))
        with self.assertRaises(ValueError):
            memory_styles.style_text("nope-not-a-style")

    def test_usage_and_fallback(self):
        tracker = UsageTracker(self.root)
        tracker.record("demo", "demo-offline",
                       {"prompt_tokens": 10, "completion_tokens": 5})
        self.assertIn("1 requests", tracker.describe())

        class RateLimited:
            name, model = "limited", "m1"
            def chat(self, messages, tools=None, effort=None):
                raise ProviderError("slow down", status=429)

        chain = FallbackProvider([RateLimited(), DemoProvider()])
        result = chain.chat([{"role": "user", "content": "hello"}])
        self.assertIn("demo provider", result["content"])
        self.assertEqual(result["_provider"], "demo")

    def test_slash_generate_and_data_commands(self):
        app = self.app()
        out, _ = app.slash("/doc notes.md My Notes")
        self.assertTrue((self.root / "notes.md").exists(), out)
        out, _ = app.slash("/slides deck.pptx My Deck")
        self.assertTrue(zipfile.is_zipfile(self.root / "deck.pptx"), out)
        (self.root / "d.csv").write_text("x,y\n1,2\n3,4\n")
        out, _ = app.slash("/data d.csv")
        self.assertIn("Analyzed 2 rows", out)
        self.assertIn("Chart artifact", out)
        app.close()

    def test_web_ui_endpoints(self):
        app = self.app()
        server = make_server(app, host="127.0.0.1", port=0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{port}"
        try:
            page = urllib.request.urlopen(base + "/", timeout=10).read().decode()
            self.assertIn("FaithCode", page)
            self.assertIn("SpeechRecognition", page)  # voice, progressive
            state = json.loads(urllib.request.urlopen(
                base + "/api/state", timeout=10).read())
            self.assertEqual(state["provider"], "demo")
            req = urllib.request.Request(
                base + "/api/chat",
                data=json.dumps({"prompt": "create file web.txt with content via-web",
                                 "provider": "demo", "mode": "auto"}).encode(),
                headers={"Content-Type": "application/json"})
            data = json.loads(urllib.request.urlopen(req, timeout=30).read())
            self.assertTrue(data["session_id"])
            self.assertEqual((self.root / "web.txt").read_text(), "via-web\n")
            req = urllib.request.Request(
                base + "/api/project",
                data=json.dumps({"action": "new", "name": "Web Project"}).encode(),
                headers={"Content-Type": "application/json"})
            proj = json.loads(urllib.request.urlopen(req, timeout=10).read())
            self.assertEqual(proj["project"]["slug"], "web-project")
            export = urllib.request.urlopen(
                base + f"/api/export?id={data['session_id']}&format=md",
                timeout=10).read().decode()
            self.assertIn("web.txt", export)
        finally:
            server.shutdown()
            server.server_close()
            app.close()


if __name__ == "__main__":
    unittest.main()
