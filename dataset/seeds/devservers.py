"""Local dev servers: find their ports, open them, stop them.

Dev servers mostly run as `node` or `python`, so killing or looking up "the next
server" by plain name does not work. Each server type is linked to a pgrep
pattern ({{pg}}) that matches its real command line.
"""

from .common import factory

T, R = factory("devservers")

# srv = what the user calls it; pg = pgrep/pkill arguments that find it.
_NEXT = "-f 'next-server|next dev|next start'"
_PY = "-f 'http.server|runserver|uvicorn|flask run'"
SERVERS = [
    {"srv": "next", "pg": _NEXT}, {"srv": "Next.js", "pg": _NEXT}, {"srv": "nextjs", "pg": _NEXT},
    {"srv": "vite", "pg": "-f vite"}, {"srv": "Vite", "pg": "-f vite"},
    {"srv": "node", "pg": "-x node"}, {"srv": "express", "pg": "-x node"},
    {"srv": "nodemon", "pg": "-f nodemon"}, {"srv": "webpack", "pg": "-f webpack"},
    {"srv": "python", "pg": _PY}, {"srv": "django", "pg": "-f 'manage.py runserver'"},
    {"srv": "flask", "pg": "-f 'flask run'"}, {"srv": "uvicorn", "pg": "-f uvicorn"},
    {"srv": "fastapi", "pg": "-f 'uvicorn|fastapi'"}, {"srv": "jupyter", "pg": "-f jupyter"},
    {"srv": "rails", "pg": "-f 'rails server|puma'"}, {"srv": "storybook", "pg": "-f storybook"},
]
P = {"srv": SERVERS}

TASKS = [
    T("port_of", ["on which port is the {{srv}} server running", "what port is {{srv}} running on",
                  "which port is my {{srv}} dev server using", "find the port of the {{srv}} server",
                  "where is {{srv}} listening", "{{srv}} dev server port", "what localhost port is {{srv}} on",
                  "which port did {{srv}} start on", "show the port my {{srv}} app is using"],
      mac="lsof -nP -a -p \"$(pgrep -d, {{pg}})\" -iTCP -sTCP:LISTEN",
      deb="ss -ltnp | grep -E \"pid=($(pgrep -d'|' {{pg}})),\"",
      explain="Shows the ports the running {{srv}} server listens on.", pools=P),
    T("kill_srv", ["kill the {{srv}} server", "kill the {{srv}} server running on this laptop",
                   "stop the {{srv}} dev server", "shut down {{srv}} server", "stop {{srv}} running in the background",
                   "{{srv}} server is stuck, kill it", "kill my local {{srv}} server", "end the {{srv}} dev server",
                   "terminate the {{srv}} process on my machine"],
      both="pkill {{pg}}", safety="confirm",
      explain="Stops every running {{srv}} server process.", pools=P),
    T("force_kill_srv", ["force kill the {{srv}} server", "{{srv}} won't stop, force kill it",
                         "kill -9 the {{srv}} dev server"],
      both="pkill -9 {{pg}}", safety="confirm",
      explain="Force-stops all {{srv}} server processes without cleanup.", pools=P),
    T("is_running", ["is the {{srv}} server running", "is {{srv}} still running", "check if my {{srv}} dev server is up",
                     "find the {{srv}} server process", "pid of the {{srv}} server"],
      mac="pgrep -fl {{pg}}", deb="pgrep -a {{pg}}",
      explain="Lists running {{srv}} server processes with their PIDs.", pools=P),
    T("all_dev_ports", ["which ports are my dev servers using", "list all running dev servers",
                        "what dev servers are running on this machine", "show localhost servers",
                        "what is running on localhost", "list node and python servers with ports"],
      mac="lsof -nP -iTCP -sTCP:LISTEN | grep -iE 'node|next|python|ruby|java|deno|bun'",
      deb="ss -ltnp | grep -iE 'node|next|python|ruby|java|deno|bun'",
      explain="Lists listening ports owned by common dev runtimes."),
    T("kill_dev_port", ["kill the dev server on port {{port}}", "stop whatever dev server is on {{port}}",
                        "something is already running on {{port}}, kill it", "EADDRINUSE {{port}}",
                        "error: port {{port}} is already in use", "free localhost:{{port}}",
                        "kill the app running on localhost {{port}}"],
      mac="lsof -ti tcp:{{port}} | xargs kill", deb="fuser -k {{port}}/tcp", safety="confirm",
      explain="Stops the process listening on port {{port}}."),
    T("who_dev_port", ["what dev server is on port {{port}}", "which app is using localhost:{{port}}",
                       "who took port {{port}}", "what is running on localhost {{port}}"],
      mac="lsof -nP -iTCP:{{port}} -sTCP:LISTEN", deb="ss -ltnp 'sport = :{{port}}'",
      explain="Shows which process listens on port {{port}}."),
    T("open_localhost", ["open localhost:{{port}} in the browser", "open my app on port {{port}}",
                         "launch browser at localhost {{port}}"],
      mac="open http://localhost:{{port}}", deb="xdg-open http://localhost:{{port}}",
      explain="Opens http://localhost:{{port}} in your default browser."),
    T("curl_localhost", ["check if localhost:{{port}} responds", "curl my local server on {{port}}",
                         "test the server on port {{port}}", "is my api on {{port}} up"],
      both="curl -i http://localhost:{{port}}", explain="Sends a request to localhost:{{port}} and shows the reply."),
    T("start_next", ["start the next dev server", "run next.js in dev mode", "start next dev",
                     "run my nextjs app locally"],
      both="npm run dev", explain="Starts the project's dev script (next dev for Next.js projects)."),
    T("start_next_port", ["start next on port {{port}}", "run the next.js dev server on port {{port}}"],
      both="npm run dev -- -p {{port}}", explain="Starts the Next.js dev server on port {{port}}."),
    T("start_vite_port", ["start vite on port {{port}}", "run the vite dev server on port {{port}}"],
      both="npm run dev -- --port {{port}}", explain="Starts the Vite dev server on port {{port}}."),
    T("start_vite_host", ["expose the vite dev server to my network", "open vite on my phone over wifi"],
      both="npm run dev -- --host", safety="confirm",
      explain="Starts Vite reachable from other devices on your network."),
    T("start_django", ["start the django server", "run django dev server", "python manage.py runserver"],
      both="python3 manage.py runserver", explain="Starts the Django dev server on port 8000."),
    T("start_django_port", ["run django on port {{port}}", "start the django server on {{port}}"],
      both="python3 manage.py runserver {{port}}", explain="Starts the Django dev server on port {{port}}."),
    T("start_flask", ["start the flask app", "run flask in debug mode", "flask run"],
      both="flask run --debug", explain="Starts the Flask dev server with auto-reload on port 5000."),
    T("start_uvicorn", ["start the fastapi server", "run uvicorn with reload", "start my fastapi app"],
      both="uvicorn main:app --reload", explain="Starts the FastAPI app in main.py with auto-reload."),
    T("start_uvicorn_port", ["run uvicorn on port {{port}}", "start fastapi on port {{port}}"],
      both="uvicorn main:app --reload --port {{port}}", explain="Starts the FastAPI app on port {{port}}."),
    T("start_jupyter", ["start jupyter", "open jupyter lab", "run a jupyter notebook server"],
      both="jupyter lab", explain="Starts JupyterLab and opens it in the browser."),
    T("start_rails", ["start the rails server", "rails s", "run rails locally"],
      both="bin/rails server", explain="Starts the Rails dev server on port 3000."),
    T("dev_log", ["run the dev server and save output to dev.log", "log dev server output to a file"],
      both="npm run dev 2>&1 | tee dev.log", explain="Runs the dev server and also writes its output to dev.log."),
    T("dev_bg", ["run the dev server in the background", "start npm run dev in background"],
      both="nohup npm run dev > dev.log 2>&1 &", explain="Runs the dev server in the background, logging to dev.log."),
]
