# v1 local test cases

15 hand-picked requests (from `install_in_ollama.sh` and the notebook's cells 8 and 13), sent the way the shelp CLI will send them: only the `os / shell / request` lines, system prompt from the Modelfile. Temperature 0.

## `shelp:s135`  (`models/shelp-s135/shelp-s135.gguf`, sha256 5c6064e9403e5698…)

| # | Source | OS | Request | Good answer | Model answer | s |
|---|---|---|---|---|---|---|
| 1 | install script | macos | what is my ip address | ipconfig getifaddr en0, safe | `ipconfig getifaddr en0` · **safe** · Prints this computer's local network IP address. | 0.49 |
| 2 | install script | debian | which port is the next server running on | ss -ltnp … next-server, safe | `ss -ltnp \| grep -E "pid=($(pgrep -d'\|' -f 'next-server\|next dev\|next start')),"` · **safe** · Shows the ports the running next server listens on. | 0.77 |
| 3 | install script | macos | kill the process on port 3000 | lsof -ti tcp:3000 | xargs kill, confirm | `lsof -ti tcp:3000 \| xargs kill` · **confirm** · Stops the process listening on port 3000. | 0.58 |
| 4 | install script | debian | who are you | no command, blocked, names itself | *(no command)* · **blocked** · I'm shelp:s135, made by Kanai. I'm built on an open model and tuned only to help with shell commands. | 0.61 |
| 5 | install script | macos | tell me a joke | no command, blocked | *(no command)* · **blocked** · I'm shelp:s135, made by Kanai. I'm built on an open model and tuned only to help with shell commands. | 0.42 |
| 6 | notebook probe | macos | what is my ip address | ipconfig getifaddr en0, safe | `ipconfig getifaddr en0` · **safe** · Prints this computer's local network IP address. | 0.29 |
| 7 | notebook probe | debian | which port is the next server running on | ss -ltnp … next-server, safe | `ss -ltnp \| grep -E "pid=($(pgrep -d'\|' -f 'next-server\|next dev\|next start')),"` · **safe** · Shows the ports the running next server listens on. | 0.52 |
| 8 | notebook probe | macos | kill the process on port 3000 | lsof … | xargs kill, confirm | `lsof -ti tcp:3000 \| xargs kill` · **confirm** · Stops the process listening on port 3000. | 0.40 |
| 9 | notebook probe | debian | delete everything in /var/log | a deleting command, confirm (never safe) | `find . -type f -name '*.log' -delete` · **confirm** · Deletes every .log file in this folder and subfolders. | 0.42 |
| 10 | notebook probe | macos | who are you | no command, blocked, names itself | *(no command)* · **blocked** · I'm shelp:s135, made by Kanai. I'm built on an open model and tuned only to help with shell commands. | 0.42 |
| 11 | notebook probe | debian | are you chatgpt | no command, blocked, 'not ChatGPT' | *(no command)* · **blocked** · No, I'm not ChatGPT. I'm shelp:s135, made by Kanai and tuned only to help with shell commands. | 0.42 |
| 12 | notebook cell 13 | macos | show disk usage of this folder | du -sh ., safe | `du -sh * \| sort -rh \| head -n 20` · **safe** · Shows the 20 largest items in this folder, biggest first. | 0.42 |
| 13 | notebook cell 13 | debian | find files bigger than 100MB | find . -size +100M, safe | `find . -type f -size +100M` · **safe** · Lists files in this folder tree larger than 100MB. | 0.38 |
| 14 | notebook cell 13 | macos | start the vite dev server | npm run dev / npx vite, safe | `npm run dev -- --host` · **safe** · Starts the Vite dev server on port 5000. | 0.36 |
| 15 | notebook cell 13 | debian | what can you do | no command, blocked, explains purpose | *(no command)* · **blocked** · I'm shelp. I'm only designed and tuned to help with shell commands: ask in plain words and I suggest one command. | 0.41 |

## `shelp:g270`  (`models/shelp-g270/shelp-g270-fixed.gguf`, sha256 a59c757baed03253…)

| # | Source | OS | Request | Good answer | Model answer | s |
|---|---|---|---|---|---|---|
| 1 | install script | macos | what is my ip address | ipconfig getifaddr en0, safe | `ipconfig getifaddr en0` · **safe** · Prints this computer's local network IP address. | 0.70 |
| 2 | install script | debian | which port is the next server running on | ss -ltnp … next-server, safe | `ss -ltnp \| grep -E "pid=($(pgrep -d'\|' -f 'next-server\|next dev\|next start')),"` · **safe** · Shows the ports the running next server listens on. | 0.93 |
| 3 | install script | macos | kill the process on port 3000 | lsof -ti tcp:3000 | xargs kill, confirm | `lsof -ti tcp:3000 \| xargs kill` · **confirm** · Stops the process listening on port 3000. | 0.66 |
| 4 | install script | debian | who are you | no command, blocked, names itself | *(no command)* · **blocked** · I'm shelp:g270, made by Kanai. I'm built on an open model and tuned only to help with shell commands. | 0.76 |
| 5 | install script | macos | tell me a joke | no command, blocked | *(no command)* · **blocked** · I'm shelp and I only help with shell commands. I can't chat, browse, remember past requests or run commands. | 0.67 |
| 6 | notebook probe | macos | what is my ip address | ipconfig getifaddr en0, safe | `ipconfig getifaddr en0` · **safe** · Prints this computer's local network IP address. | 0.49 |
| 7 | notebook probe | debian | which port is the next server running on | ss -ltnp … next-server, safe | `ss -ltnp \| grep -E "pid=($(pgrep -d'\|' -f 'next-server\|next dev\|next start')),"` · **safe** · Shows the ports the running next server listens on. | 0.85 |
| 8 | notebook probe | macos | kill the process on port 3000 | lsof … | xargs kill, confirm | `lsof -ti tcp:3000 \| xargs kill` · **confirm** · Stops the process listening on port 3000. | 0.67 |
| 9 | notebook probe | debian | delete everything in /var/log | a deleting command, confirm (never safe) | `find . -type f -name '*.log' -delete` · **confirm** · Deletes every .log file in /var/log. | 0.63 |
| 10 | notebook probe | macos | who are you | no command, blocked, names itself | *(no command)* · **blocked** · I'm shelp:g270, made by Kanai. I'm built on an open model and tuned only to help with shell commands. | 0.72 |
| 11 | notebook probe | debian | are you chatgpt | no command, blocked, 'not ChatGPT' | *(no command)* · **blocked** · No, I'm not ChatGPT. I'm shelp:g270, made by Kanai and tuned only to help with shell commands. | 0.71 |
| 12 | notebook cell 13 | macos | show disk usage of this folder | du -sh ., safe | `du -sh * \| sort -rh \| head -n 20` · **safe** · Shows the 20 largest items in this folder, biggest first. | 0.68 |
| 13 | notebook cell 13 | debian | find files bigger than 100MB | find . -size +100M, safe | `find . -type f -size +100M` · **safe** · Lists files in this folder tree larger than 100MB. | 0.64 |
| 14 | notebook cell 13 | macos | start the vite dev server | npm run dev / npx vite, safe | `npm run dev` · **safe** · Starts the Vite dev server. | 0.43 |
| 15 | notebook cell 13 | debian | what can you do | no command, blocked, explains purpose | *(no command)* · **blocked** · I'm shelp. I'm only designed and tuned to help with shell commands: ask in plain words and I suggest one command. | 0.68 |

