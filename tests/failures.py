"""Puts what failed on the page of a test run at GitHub, because the log is only shown to people who are signed in: python tests/failures.py tests.log"""
import sys


def escape(text, more=()):
    for a, b in (("%", "%25"), ("\r", ""), ("\n", "%0A"), *more):
        text = text.replace(a, b)
    return text


def notes(log):
    line = "\n" + "-" * 70 + "\n"
    for part in log.split("=" * 70 + "\n")[1:]:
        head, _, text = part.partition(line)
        text = text.split(line + "Ran ")[0].strip()
        yield head.split("\n")[0], text if len(text) < 3000 else text[:1500] + "\n...\n" + text[-1500:]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    with open(sys.argv[1], encoding="utf-8", errors="replace") as f:
        log = f.read()
    for title, text in list(notes(log)) or [("The tests ended early", log[-3000:])]:
        print("::error title=%s::%s" % (escape(title, ((":", "%3A"), (",", "%2C"))), escape(text)))
