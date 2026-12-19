# Security policy

## Reporting a vulnerability

Please **do not open a public issue** for security problems. Use GitHub's private
vulnerability reporting instead: on <https://github.com/Kanai2003/shelp>, open the
**Security** tab and choose **Report a vulnerability**. We aim to reply within a week.

Useful details: shelp version (`shelp --version`), OS, install method (.deb, Homebrew, source),
and steps to reproduce.

## Scope

In scope, for example:

- shelp running, or causing the shell hook to run, a command without the user pressing Enter;
- the daemon's Unix socket being reachable by another local user, or other privilege problems;
- the installer (`install.sh`), the `.deb` packages or the Homebrew formula installing
  something other than what they claim, or skipping checksum verification.

Not security bugs (but welcome as normal issues): the model suggesting a wrong command, or
labelling a risky command `safe`. shelp's model is small and makes mistakes, which is why it
never runs anything itself. Please include the request and the answer so the dataset and the
guard patterns can be improved.

## Supported versions

Only the latest release gets fixes.
