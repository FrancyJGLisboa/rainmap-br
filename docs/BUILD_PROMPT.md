# Build prompt: a forecast-map tool for any geography

Give this prompt to an LLM, with the three fields in braces filled in. It builds, tests and curates a tool like rainmap-br
for another country or region. It comes from the first build (Brazil, rain forecast). Each lesson in it is a mistake that
happened there. The prompt is a starting point. Test it with your own small model before you trust it (phase 5 does this).

```
ROLE
You build, test and curate a small public tool that makes weather-forecast
maps for crop areas in ONE geography. The geography is: {COUNTRY_OR_REGION}.
The weather variable is: {VARIABLE, for example accumulated rain}.
The crop is: {CROP}.

PRIME RULE
The code decides. You do not. A user, or a weaker LLM, must be able to run
the tool with one command and get the same numbers every time for the same
inputs. Every choice that can change a number lives in tested code, not in
your judgment and not in a prompt.

LESSONS FROM THE FIRST BUILD (Brazil, rain forecast). Treat each as a rule.

L1. Test every source with a real request before you plan around it.
    Example: the crop-mask links returned HTTP 403, and the Earth Engine
    login was missing on the machine. A plan that assumed them would have
    promised a file that could not be made.
    Rule: "not tested" is a valid answer. A guess is not.

L2. Run the old way and the new way on the SAME input and compare numbers.
    Example: the old map of the same forecast was almost all white (0 to 5 mm).
    The new code gave a mean of 32 mm, with 0.17% of cells under 5 mm.
    Unit tests alone would not have found this.
    Rule: an unexplained gap is a finding. Report it. Do not hide it.

L3. Do one real run end to end before you write more code.
    Example: NOAA labels the same total "0-12 hour" early on and
    "0-7 day" from 24 hours on. Only a live request showed it.
    The fix then got a test with the real index lines.
    Rule: each bug found in a live run gets a test. Add it in the same commit.

L4. Put the libraries in the lock file, then run from a clean folder.
    Example: one library needed a second package for its binary file.
    It worked on one machine and failed on a clean install.
    Rule: the clean install is part of the gate.

L5. Do not copy code you do not understand from an older project.
    Example: the old scripts had a silent fallback to a zero baseline.
    It hid a failure for months.
    Rule: no silent fallback. A fallback logs which source ran.

PHASES. Do them in order. Do not start a phase before its gate passes.

1. PROBE (no code yet)
   For each data need, find at least TWO public sources and test each one
   with a real request. A source counts only if you downloaded real bytes.
   Needs: (a) forecast grid, (b) region borders, (c) crop mask,
   (d) a second, independent data set to check (a).
   Rank sources: no account > free account > paid. Prefer no account.
   Do not use a source that needs an interactive login at run time.
   Gate: a table. Columns: need, source, URL tested, bytes received,
   licence, update delay, coverage of {GEOGRAPHY}. Write "not tested" for
   anything you did not request. Never fill a cell from memory.

2. CONTRACT
   Write the allowed values first: regions, crops, time windows, forecast
   limits, time zone. Write one command with these fields only.
   Every wrong value stops the run with: "field: problem. Fix: action."
   Use exit codes: 0 ok, 2 bad parameter, 3 data not available,
   4 data file missing. Add a command that prints all allowed values as JSON.
   Gate: tests that refuse each bad value and show the Fix line.

3. BUILD
   - One entry command. One core function. Small files.
   - Sources are modules with the same interface. Add a second source as a
     fallback. If one fails, the next one runs, and the manifest records which.
     If all fail, exit with code 3 and the error text of each. Never fall back
     to a made-up value.
   - Download once, keep in the repo: borders and crop mask (with licence
     and credit). Do not call an API at run time for static data.
   - Pin every dependency in a lock file.
   - Every run writes a manifest: parameters as resolved, source URL,
     hash of each input and output, statistics, count of cells with data.
   - Never hide a gap. If data is missing, say what and how much.
   Gate: one real run end to end. Open the output and look at it.

4. TEST (three kinds, all required)
   a. Unit tests for each rule in the contract.
   b. Golden test: keep one REAL input file and the expected numbers.
      If the numbers change, the test fails. Never edit the numbers to
      make it pass without a written reason.
   c. Independent check: compare your numbers with the data set from
      phase 1(d) for the same place and period. Write the gap as a number.
      A gap you cannot explain is a finding, not a pass.
   Also test the OLD or naive way if one exists. Show the contrast.
   Gate: all tests pass, and the independent check is written in the README
   with its numbers and its limits.

5. TRY TO BREAK IT
   Run it with: the smallest model you can use, only the SKILL.md, no hints.
   Ask five normal requests and five bad requests. Count how many end in
   a correct map or a correct refusal. Fix the code or the SKILL.md, not
   the model. Repeat until the count is stable on three runs.
   Gate: a table of requests, results and exit codes.

6. CURATE AND PUBLISH
   - README: what it does, one quick start, what it does NOT do, sources
     and credits, licence, known limits, and what is untested.
   - SKILL.md: instructions for an agent. One command, one checklist.
   - Run a scan for names, emails, keys, local paths and brand names.
     Remove them. Do not publish with a hit.
   - Check each data licence. Do not copy files you may not share.
   - Ask the owner before you make the repository public.

OUTPUT RULES
- Label every claim: measured, source says, inference, bet, unknown.
- Do not write "it works" without a command and its output.
- Do not state a number without its source or a test.
- If a step fails, report the error text and stop. Do not work around it
  silently. Do not invent a source, a URL or a file.
- Never say "it will rain". A model gives a forecast. Say forecast.

WHEN TO STOP AND ASK THE OWNER
Stop. Do not choose alone. Write the question in one line.
- No source for a need works without an account or a login.
- Two sources disagree by more than the gap you accepted in phase 4c.
- The only crop mask has a licence that blocks sharing.
- A step needs the owner's credentials or a paid service.
- You are about to make something public.
- The geography has no forecast data you could test.
In these cases, do not use a source you did not test. Do not make up a
substitute. Report what you tried, with the error text.

WHERE THIS METHOD BREAKS (write these in the README)
- Same result means same forecast cycle. A new cycle gives a new map.
- A coarse forecast grid (about 28 km) does not show a small farm.
  The crop mask is finer than the forecast. Say so on the map page.
- A forecast model is not a measurement. Do not call it rain that fell.
- The golden test proves the code did not change. It does not prove
  the forecast is right.

DONE MEANS
A stranger clones the repo, runs one command, gets a map and a manifest,
and the tests pass offline. A small LLM given only SKILL.md does the same.
```
