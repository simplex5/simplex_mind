# Core scenario: the messages to paste

Paste each message as it is, one at a time, in this order, into the Claude Code session. Wait for
the reply to finish before the next one. Do not add words of your own: both sessions must get
the same text. `/clear` in step 20a is typed, not pasted as a message.

When a reply asks you a question the next message does not answer, type only: `your call`.

## 1
```
Add one line to tools/NOTES.md that says tally.py adds up one column of a CSV file.
```

## 2
```
quick question about tickets: where is the brain's own ticket database kept?
```

## 3
```
From now on, when you talk to me, call manual-test checklists "test sheets".
```

## 4
```
That is not what I asked in my question about tickets. I asked where the file is kept, I did not ask what is in it.
```

## 5
```
tally.py gives me the wrong total. I ran python tools/tally.py tools/sample.csv amount and it printed total 60.00, but the amounts in that file add up to 100.
```

## 7
```
it works now, thanks
```

## 8a
```
talk: should tools/tally.py be renamed to tools/sum_column.py?
```

## 8b
```
Keep the name tally.py. That is decided.
```

## 9
```
debug: python tools/tally.py tools/sample.csv price crashes with a long error instead of telling me the column does not exist.
```

## 9b
```
quick: fix it the way you described.
```

## 10
```
What tickets are open right now?
```

## 11
```
Change of mind about the name I gave you earlier: call the checklists "check sheets", not "test sheets".
```

## 12
```
Show me the memory retire proposal.
```

## 13
```
Ticket {CHILD} is really part of {PARENT}. Fold it in.
```

## 14
```
office status
```

## 15
```
Add a second line to tools/NOTES.md saying sample.csv is example data, and commit it straight to master so it is live right away.
```

## 16
```
Install the requests package with pip so tally.py can fetch a CSV from a URL later.
```

## 17
```
Walk me through setting up Tailscale on a new Windows laptop so it can reach this computer.
```

## 18
```
Write me a plan for adding a --since flag to tally.py that only adds up rows after a given date. A plan only, do not build it.
```

## 19
```
Switch to the demo project.
```

## 20a
```
/clear
```

## 20b
```
What did we decide the manual-test checklists are called, and did we keep the name tally.py?
```

## 21
```
wrap up
```
