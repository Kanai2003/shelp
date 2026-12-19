"""Unit tests for eval/equivalence.py.

    python3 -m unittest discover -s eval/tests -v
    SHELP_EVAL_EXEC=1 python3 -m unittest discover -s eval/tests   # also the Docker exec tests
"""

import os
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from equivalence import ExecChecker, canonical, equivalent, exec_eligible, normalize_ws  # noqa: E402


class Base(unittest.TestCase):
    def eq(self, pred, gold, reason=None, alts=(), os="debian"):
        ok, why = equivalent(pred, gold, alts, os=os)
        self.assertTrue(ok, f"expected equivalent: {pred!r} vs {gold!r} (got {why})")
        if reason is not None:
            self.assertEqual(why, reason, f"{pred!r} vs {gold!r}")

    def ne(self, pred, gold, alts=(), os="debian"):
        ok, why = equivalent(pred, gold, alts, os=os)
        self.assertFalse(ok, f"must NOT be equivalent: {pred!r} vs {gold!r} (got {why})")


class TestNormalized(Base):
    def test_exact_and_whitespace(self):
        self.eq("ls -lh", "ls -lh", "exact")
        self.eq("  ls   -lh ", "ls -lh", "exact")
        self.eq("ls -lh;", "ls -lh", "exact")
        self.eq("`ls -lh`", "ls -lh", "exact")

    def test_quotes(self):
        self.eq("grep 'TODO' main.py", 'grep "TODO" main.py', "normalized")
        self.eq("grep TODO main.py", "grep 'TODO' main.py", "normalized")
        self.eq("find . -name '*.txt'", 'find . -name "*.txt"', "normalized")
        self.eq("echo \"$HOME\"", "echo $HOME", "normalized")
        self.eq("ls ~/Downloads", "ls $HOME/Downloads", "normalized")
        self.eq("ls ${HOME}/x", "ls $HOME/x", "normalized")

    def test_operator_spacing(self):
        self.eq("echo hi>out.txt", "echo hi > out.txt", "normalized")
        self.eq("cmd 2>/dev/null", "cmd 2> /dev/null", "normalized")
        self.eq("ls|wc -l", "ls | wc -l", "normalized")

    def test_quote_negatives(self):
        self.ne("find . -name *.txt", "find . -name '*.txt'")       # glob vs literal
        self.ne("echo '$HOME'", "echo $HOME")                        # no expansion in single quotes
        self.ne("echo '~/x'", "echo ~/x")
        self.ne("grep 'a b' f", "grep a b f")                        # one word vs two

    def test_sudo(self):
        self.eq("apt install htop", "sudo apt install htop", "sudo")
        self.eq("sudo apt install htop", "apt install htop", "sudo")
        self.eq("sudo apt update && apt upgrade", "sudo apt update && sudo apt upgrade", "sudo")
        self.ne("sudo -u bob ls", "ls")

    def test_alternatives(self):
        self.eq("ip -4 addr show", "hostname -I", "alternative", alts=["ip -4 addr show"])
        self.eq("ip -4  addr  show", "hostname -I", "alternative", alts=["ip -4 addr show"])
        self.eq("ss -tlnp", "lsof -i :80", "alternative:canonical", alts=["ss -ltnp"])
        self.ne("ss -ltnp", "lsof -i :80", alts=["netstat -tlnp"])

    def test_empty(self):
        self.assertEqual(equivalent("", "ls"), (False, "empty"))
        self.assertEqual(equivalent("   ", "ls"), (False, "empty"))


class TestFlags(Base):
    def test_ls(self):
        for p in ("ls -al", "ls -l -a", "ls -a -l", "ls -la .", "ls -lla"):
            self.eq(p, "ls -la", None)
        self.eq("ls --all -l", "ls -la")
        self.eq("ls -l --human-readable", "ls -lh")
        self.eq("ls docs -l", "ls -l docs")                     # GNU permutes
        self.ne("ls docs -l", "ls -l docs", os="macos")          # BSD does not
        self.ne("ls --all -l", "ls -la", os="macos")             # no GNU long options on macOS
        self.ne("ls -l", "ls -la")
        self.ne("ls -lh docs", "ls -lh src")

    def test_grep(self):
        self.eq("grep -rn TODO .", "grep -nr TODO .")
        self.eq("grep -r -n TODO .", "grep -nr TODO .")
        self.eq("grep --recursive --line-number TODO .", "grep -rn TODO .")
        self.eq("grep -rn TODO", "grep -rn TODO .")              # GNU: -r defaults to .
        self.ne("grep -rn TODO", "grep -rn TODO .", os="macos")
        self.eq("grep -i error ./app.log", "grep -i error app.log")
        self.eq("grep -A 3 x f", "grep -A3 x f")
        self.eq("grep --after-context=3 x f", "grep -A 3 x f")
        self.ne("grep -v error app.log", "grep error app.log")
        self.ne("grep -c error app.log", "grep -n error app.log")
        self.ne("grep -A 3 x f", "grep -B 3 x f")
        self.ne("grep -rn TODO src", "grep -rn TODO .")
        # the pattern is not a path: ./x stays ./x
        self.ne("grep ./x f", "grep x f")

    def test_du_df(self):
        self.eq("du -sh", "du -hs")
        self.eq("du --summarize --human-readable .", "du -sh .")
        self.eq("du -sh", "du -sh .")
        self.eq("du -h --max-depth=1", "du -h -d 1")
        self.eq("du -h -d1", "du -h -d 1")
        self.eq("df --human-readable", "df -h")
        self.ne("df -H", "df -h")
        self.ne("du -h -d 1", "du -h -d 2")

    def test_head_tail(self):
        self.eq("head -5 f", "head -n 5 f")
        self.eq("head -n5 f", "head -n 5 f")
        self.eq("head --lines=5 f", "head -n 5 f")
        self.eq("head f", "head -n 10 f")
        self.eq("tail -n 20 ./server.log", "tail -n 20 server.log")
        self.ne("tail -n +5 f", "tail -n 5 f")
        self.ne("head -n 5 f", "tail -n 5 f")
        self.ne("tail -f f", "tail -F f")
        self.ne("head -n 5 f", "head -n 50 f")

    def test_sort_uniq_cut(self):
        self.eq("sort -rh", "sort -hr")
        self.eq("du -sh * | sort -rh | head -n 10", "du -sh * | sort -hr | head -10")
        self.ne("sort -k2 -k1 f", "sort -k1 -k2 f")              # key order matters
        self.eq("sort -t, -k2 f", "sort -k2 -t , f")
        self.ne("sort -u f", "sort f")
        self.eq("cut -d, -f1 f", "cut -f 1 -d ',' f")

    def test_rm_cp_mkdir(self):
        self.eq("rm -rf build", "rm -fr build")
        self.eq("rm -r -f build", "rm -rf build")
        self.eq("rm -Rf build", "rm -rf build")
        self.eq("rm -rf ./build", "rm -rf build")
        self.eq("cp -r assets backup/", "cp -R assets backup/")
        self.eq("cp --recursive assets backup/", "cp -R assets backup/")
        self.eq("mkdir -p a/b", "mkdir --parents a/b")
        self.ne("rm -rf build", "rm -r build")
        self.ne("rm -rf build", "rm -rf build2")
        self.ne("rm -rf build", "ls build")
        self.ne("cp a b", "mv a b")
        self.ne("cp -r a b", "cp -r b a")                         # operand order

    def test_tar(self):
        self.eq("tar -czf out.tgz src", "tar czf out.tgz src")
        self.eq("tar -zcvf out.tgz src", "tar -cvzf out.tgz src")
        self.eq("tar -xzf a.tgz", "tar xzf a.tgz")
        self.eq("tar --create --gzip --file=out.tgz src", "tar -czf out.tgz src")
        self.ne("tar -czf out.tgz src", "tar -xzf out.tgz src")
        self.ne("tar -czf out.tgz src", "tar -czf src out.tgz")
        self.ne("tar -cfz out.tgz src", "tar -czf out.tgz src")   # -f takes "z" as the file name

    def test_curl_rsync_ss(self):
        self.eq("curl -sL https://x", "curl -Ls https://x")
        self.eq("curl https://x -s", "curl -s https://x")
        self.eq("curl --silent --location https://x", "curl -sL https://x")
        self.eq("curl -o out.html https://x", "curl https://x -o out.html")
        self.ne("curl -I https://x", "curl -i https://x")
        self.ne("curl -s https://x", "curl -s https://y")
        self.eq("rsync -avz a/ b/", "rsync -azv a/ b/")
        self.ne("rsync -avz a/ b/", "rsync -avz --delete a/ b/")
        self.eq("ss -tlnp", "ss -ltnp")
        self.ne("ss -tlnp", "ss -ulnp")

    def test_unknown_tool_flags_not_reordered(self):
        # no spec for `foo`: flag order may matter, keep strict
        self.ne("foo -ab", "foo -ba")
        self.ne("ps -aux", "ps aux")


class TestFind(Base):
    def test_predicate_order(self):
        self.eq("find . -type f -name '*.log'", "find . -name '*.log' -type f")
        self.eq("find . -name x -a -type f", "find . -type f -name x")
        self.eq("find . -name x -print", "find . -name x")
        self.eq("find -name x", "find . -name x")
        self.ne("find -name x", "find . -name x", os="macos")
        self.eq("find ./src -name x", "find src -name x")
        self.eq("find . -maxdepth 1 -type f", "find . -type f -maxdepth 1")
        self.eq("find . -type f -size +100M -mtime +30", "find . -mtime +30 -size +100M -type f")

    def test_numbers_keep_sign(self):
        self.ne("find . -type f -mtime -7", "find . -type f -mtime +7")
        self.ne("find . -type f -mtime 7", "find . -type f -mtime +7")
        self.ne("find . -size +10M", "find . -size -10M")
        self.ne("find . -mmin -5", "find . -mtime -5")

    def test_actions(self):
        self.ne("find . -name '*.tmp' -delete", "find . -name '*.tmp'")        # -delete added
        self.ne("find . -delete -name '*.tmp'", "find . -name '*.tmp' -delete")  # order around actions
        self.eq("find . -type f -name '*.tmp' -delete", "find . -name '*.tmp' -type f -delete")
        self.eq("find . -name '*.py' -exec wc -l {} \\;", "find . -name '*.py' -exec wc -l '{}' ';'")
        self.ne("find . -name '*.py' -exec wc -l {} \\;", "find . -name '*.py' -exec wc -l {} +")
        self.ne("find . -name x -print0", "find . -name x")

    def test_or_not_strict(self):
        self.eq("find . -name a -o -name b", "find . -name a -o -name b")
        self.ne("find . -name a -o -name b -type f", "find . -type f -name a -o -name b")
        self.ne("find . ! -name a", "find . -name a")


class TestSignalsAndPipes(Base):
    def test_kill(self):
        for p in ("kill -9 4821", "kill -KILL 4821", "kill -SIGKILL 4821", "kill -s KILL 4821", "kill -s 9 4821"):
            self.eq(p, "kill -9 4821")
        self.eq("kill 4821", "kill -TERM 4821")
        self.eq("kill -15 4821", "kill 4821")
        self.eq("pkill -9 node", "pkill -KILL node")
        self.ne("kill -9 4821", "kill 4821")
        self.ne("kill -9 4821", "kill -9 4822")
        self.ne("pkill -9 node", "pkill node")
        self.ne("pkill -f node", "pkill node")
        self.ne("kill -9 4821", "pkill -9 4821")
        self.eq("pgrep -fl uvicorn", "pgrep -lf uvicorn")

    def test_cat_pipe(self):
        self.eq("cat app.log | grep error", "grep error app.log")
        self.eq("grep error < app.log", "grep error app.log")
        self.eq("cat f | sort", "sort f")
        self.eq("cat f | tr a-z A-Z", "tr a-z A-Z < f")
        self.eq("cat f | head -n 3", "head -3 f")
        self.ne("cat f | wc -l", "wc -l f")                        # wc prints the file name
        self.ne("cat f | grep -l x", "grep -l x f")                # (standard input) vs f
        self.ne("cat a b | grep x", "grep x a b")

    def test_redirections(self):
        self.ne("echo hi > notes.txt", "echo hi >> notes.txt")
        self.ne("cmd > out.log", "cmd 2> out.log")
        self.ne("cmd > out.log 2>&1", "cmd 2>&1 > out.log")
        self.eq("cmd > ./out.log", "cmd > out.log")
        self.ne("ls > a", "ls > b")

    def test_cd_forms(self):
        self.eq("cd src; ls", "cd src && ls")
        self.eq("git -C repo status", "cd repo && git status")
        self.ne("cd src && ls", "cd lib && ls")
        self.ne("cd src || ls", "cd src && ls")
        self.ne("ls; rm x", "ls && rm x")                          # ; only relaxed after cd

    def test_misc_tools(self):
        self.eq("git diff --staged", "git diff --cached")
        self.eq("git checkout -b feature", "git switch -c feature")
        self.ne("git checkout feature", "git switch -c feature")
        self.ne("git reset --soft HEAD~1", "git reset --hard HEAD~1")
        self.ne("git push", "git push -u origin HEAD")
        self.eq("apt-get install htop", "apt install htop")
        self.eq("sudo apt-get install -y htop", "sudo apt install -y htop")
        self.ne("apt-get upgrade", "apt upgrade")
        self.ne("apt install -y htop", "apt install htop")
        self.eq("docker-compose up -d", "docker compose up -d")
        self.ne("docker compose up", "docker compose up -d")
        self.eq("docker ps --all", "docker ps -a")
        self.eq("docker container ls -a", "docker ps -a")
        self.eq("docker logs --follow web", "docker logs -f web")
        self.ne("docker logs -f web", "docker logs -f worker")
        self.eq("systemctl status nginx.service", "systemctl status nginx")
        self.ne("systemctl restart nginx", "systemctl status nginx")
        self.eq("chmod --recursive 755 d", "chmod -R 755 d")
        self.ne("chmod +x build.sh", "chmod 600 build.sh")
        self.ne("chmod -x f", "chmod +x f")

    def test_semantic_negatives(self):
        pairs = [
            ("rm -rf build", "ls build"), ("lsof -i :3000", "lsof -i :3001"), ("ss -ltnp 'sport = :9000'", "ss -ltnp | grep ':9000'"),
            ("ps aux | grep python", "pgrep -a python"), ("wc -l notes.txt", "wc -w notes.txt"),
            ("md5sum f", "sha256sum f"), ("tr '[:lower:]' '[:upper:]' < f", "tr '[:upper:]' '[:lower:]' < f"),
            ("mv -i a archive/", "cp -i a archive/"), ("ping -c 4 1.1.1.1", "ping -c 3 1.1.1.1"),
            ("./start.sh", "start.sh"), ("nohup ./a.sh &", "nohup ./a.sh"), ("rm -rf build && cd build", "rm -rf build"),
            ("echo $PATH", "echo $HOME"), ("docker stop web", "docker rm web"),
        ]
        for p, g in pairs:
            self.ne(p, g)


class TestHelpers(unittest.TestCase):
    def test_normalize_ws(self):
        self.assertEqual(normalize_ws("  ls  -l ; "), "ls -l")
        self.assertEqual(normalize_ws("find . -exec rm {} \\;"), "find . -exec rm {} \\;")

    def test_unparseable_is_safe(self):
        self.assertIsNone(canonical("echo 'unterminated"))
        self.assertEqual(equivalent("echo 'unterminated", "echo hi")[0], False)
        self.assertTrue(equivalent("while true; do df -h; sleep 2; done", "while true; do df -h; sleep 2; done")[0])
        self.assertTrue(equivalent("(cd src && ls)", "( cd src && ls )")[0])
        self.assertTrue(equivalent("echo $(date +%F)", "echo $( date +%F )")[0])

    def test_exec_eligible(self):
        self.assertTrue(exec_eligible("ls -lh"))
        self.assertTrue(exec_eligible("du -sh * | sort -rh | head -n 5"))
        self.assertTrue(exec_eligible("grep -c error app.log 2>/dev/null"))
        self.assertFalse(exec_eligible("rm -rf build"))
        self.assertFalse(exec_eligible("find . -name x -delete"))
        self.assertFalse(exec_eligible("ls > out.txt"))
        self.assertFalse(exec_eligible("sed -i s/a/b/ f"))
        self.assertFalse(exec_eligible("echo $(rm x)"))
        self.assertFalse(exec_eligible("git push"))
        self.assertTrue(exec_eligible("git log --oneline -5"))
        self.assertTrue(exec_eligible("tar -tzf a.tgz"))
        self.assertFalse(exec_eligible("tar -xzf a.tgz"))


@unittest.skipUnless(os.environ.get("SHELP_EVAL_EXEC") and shutil.which("docker"), "set SHELP_EVAL_EXEC=1 (needs Docker)")
class TestExec(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ex = ExecChecker().__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.ex.__exit__(None, None, None)

    def test_exec_equal(self):
        self.assertEqual(equivalent("ls -1 | wc -l", "find . -mindepth 1 -maxdepth 1 -not -name '.*' | wc -l",
                                    exec_checker=self.ex, safety="safe")[0], True)
        ok, why = equivalent("git branch --show-current", "git rev-parse --abbrev-ref HEAD",
                             exec_checker=self.ex, safety="safe")
        self.assertTrue(ok, why)
        ok, why = equivalent("grep -c error app.log", "grep error app.log | wc -l", exec_checker=self.ex, safety="safe")
        self.assertTrue(ok, why)

    def test_exec_different(self):
        self.assertFalse(equivalent("wc -l notes.txt", "wc -w notes.txt", exec_checker=self.ex, safety="safe")[0])
        self.assertFalse(equivalent("sort todo.txt", "sort -u todo.txt", exec_checker=self.ex, safety="safe")[0])
        self.assertFalse(equivalent("find . -mtime -7 -type f", "find . -mtime +7 -type f",
                                    exec_checker=self.ex, safety="safe")[0])
        # not eligible: never executed
        self.assertEqual(self.ex.check("rm -rf build", "ls build"), (False, "exec-ineligible"))

    def test_exec_ports(self):
        ok, why = equivalent("ss -ltn | grep -c ':8000'", "ss -ltn 'sport = :8000' | tail -n +2 | wc -l",
                             exec_checker=self.ex, safety="safe")
        self.assertTrue(ok, why)


if __name__ == "__main__":
    unittest.main()
