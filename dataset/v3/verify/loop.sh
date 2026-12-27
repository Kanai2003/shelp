# Runs inside a throw-away test container: every N.sh of /in in its own copy of /fix. Usage: sh loop.sh SHELL ID...
sh=$1; shift
for i in "$@"; do
  W=/tmp/w$i; cp -a /fix $W; cd $W
  [ -f /in/$i.pre ] && . /in/$i.pre >/dev/null 2>&1
  grep -q '^git\|[|&;] *git ' /in/$i.sh && cd repo
  HOME=$W USER=root PAGER=cat GIT_PAGER=cat TERM=dumb SYSTEMD_PAGER=cat timeout -s KILL 6 $sh /in/$i.sh >/tmp/o 2>/tmp/e </dev/null
  r=$?
  head -c 3000 /tmp/o >/out/$i.o; head -c 3000 /tmp/e >/out/$i.e; echo $r >/out/$i.r
  cd /
done
