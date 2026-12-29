# Builds the folder every command runs in (it is also the home folder). Usage: bash fixtures.sh NEW_DIR
set -e
mkdir "$1"; cd "$1"
for d in src docs photos projects backup logs build assets data Downloads Documents Desktop Pictures Music old_stuff dist tmp music reports scripts config public test vendor archive old copy node_modules bin .config .ssh .cache videos lib app/logs server/logs projects/api/logs; do mkdir -p "$d"; echo hello > "$d/readme.txt"; done
for f in notes.txt todo.txt readme.txt list.txt summary.md draft.md README.md notes.md CHANGELOG.md output.txt result.txt merged.txt names.txt; do printf 'hello world\nTODO: fix tests\nerror: timeout\nlocalhost 404\n' > "$f"; done
for f in app.log server.log error.log access.log debug.log out.log logs/app.log Downloads/old.log; do printf 'INFO start\nERROR failed\nWARNING slow\nerror timeout\n' > "$f"; done
printf 'name,age,city\nalice,30,Berlin\nbob,25,Paris\n' > data.csv; for f in users sales export orders people; do cp data.csv $f.csv; done
printf '{"name":"shelp","version":"1.0.0","id":1,"status":"active","scripts":{"build":"echo b"},"items":[1,2]}\n' > data.json
for f in package response config users tsconfig before after settings; do cp data.json $f.json; done
printf '[{"name":"a","status":"active","id":1},{"name":"b","status":"off","id":2}]\n' > list.json
printf 'key: value\nport: 8080\n' > config.yaml; for f in config.yml values.yaml old_config.yaml new_config.yaml settings.yaml; do cp config.yaml $f; done
printf 'services:\n  web:\n    image: nginx\n' > compose.yaml
printf 'print("hi")\n' > main.py; for f in app script manage train server cli test_api main_backup; do cp main.py $f.py; done
printf '#!/bin/sh\necho ok\n' > deploy.sh; for f in run build backup start setup install test; do cp deploy.sh $f.sh; done; chmod +x *.sh
printf '<html></html>\n' > index.html; cp index.html page.html; printf 'body{}\n' > styles.css; printf 'console.log(1)\n' > app.js; cp app.js index.js; cp app.js server.js
convert -size 64x64 xc:red photo.jpg; for f in avatar cat holiday header; do cp photo.jpg $f.jpg; done; convert photo.jpg logo.png; for f in screenshot banner icon diagram; do cp logo.png $f.png; done
ffmpeg -loglevel error -f lavfi -i testsrc=d=2:s=64x64 -f lavfi -i sine=d=2 -shortest -pix_fmt yuv420p video.mp4; for f in clip lecture demo movie holiday; do cp video.mp4 $f.mp4; done; cp video.mp4 clip.mov
ffmpeg -loglevel error -i video.mp4 -vn song.mp3; cp song.mp3 podcast.mp3; ffmpeg -loglevel error -i song.mp3 -t 0.2 song.wav; cp song.wav recording.wav
head -c 2048 /dev/urandom > report.pdf; for f in invoice.pdf manual.pdf resume.docx budget.xlsx backup.sql dump.sql disk.img ubuntu.iso; do cp report.pdf $f; done
tar -czf backup.tar.gz notes.txt; for f in release.tar.gz logs.tar.gz data.tgz source.tar.gz archive.tar.gz src.tar.gz backup.tgz project.tar.gz; do cp backup.tar.gz $f; done
tar -cf backup.tar notes.txt; cp backup.tar release.tar; cp backup.tar files.tar
tar -cJf backup.tar.xz notes.txt; tar -cjf backup.tar.bz2 notes.txt; tar --zstd -cf backup.tar.zst notes.txt
zip -q archive.zip notes.txt; for f in photos project download site-backup; do cp archive.zip $f.zip; done
gzip -k app.log server.log error.log access.log; gzip -kc data.csv > data.csv.gz
ln -sf src latest; ln -sf docs current; ln -s nowhere broken
printf 'requests\nflask\n' > requirements.txt; printf 'all:\n\techo ok\n' > Makefile; printf 'A=1\nB=two\n' > .env
sha256sum notes.txt > SHA256SUMS; : > .bashrc; : > .zshrc; : > .profile; : > empty.txt; printf 'ls\ngit status\n' > .bash_history
head -c 1500000 /dev/zero > Downloads/mid.bin; touch -d '40 days ago' Downloads/old.log
git init -q -b main repo; cd repo; git config user.email t@example.com; git config user.name T
printf 'hello\n' > README.md; mkdir -p src lib config; echo x > main.py; echo x > src/app.js; echo x > src/server.go; echo x > index.html; echo '{}' > package.json; echo x > lib/utils.ts; echo x > config/settings.yaml; echo x > Makefile; echo x > Cargo.toml
git add -A; git commit -qm init; echo more >> README.md; git commit -qam 'update readme'; echo 3 >> README.md; git commit -qam 'third'; git tag v1.0.0
for b in develop feature/login fix-typo old-experiment test-branch hotfix/payment release-1.2 staging; do git branch $b; done
git remote add origin https://github.com/acme/webapp.git; echo change >> main.py; echo new > new.txt
