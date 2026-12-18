# ParcelDesk 2.1

Extract the entire ZIP. On Windows with Python 3.12, double-click Start_ParcelDesk.bat.
The launcher creates .venv and installs dependencies over the internet. Keep the terminal
open. Visit http://localhost:8501 if needed. Stop with Ctrl+C.

Manual launch from the extracted directory in PowerShell

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe -m streamlit run app.py --server.address localhost

## Demonstration

1. Offline demo uses rules. Try "Return order 1001" then "no". Test the 30-day limit with "Return 1004 unopened".
2. Select Replay fault and Original. Ask "Return order 1001" then "Track order 9999". Expand Decision trace. Notice the injected policy lookup after a missing order.
3. Switch to Verified and repeat both prompts. The order change clears the old conversation. Inspect the trace and the local ticket in Review tickets. Test "Track 1001 and 1002" separately.
4. Open Evaluation. Inspect scenario 41 and the other failures. Download the CSV for all turns.
5. For actual model decisions start Ollama, run ollama pull qwen3:4b and select Ollama. Repeat the conversation. The live model may behave differently. Changing engines or planners resets chat. Use New conversation for independent issues.

## Evaluation

In the environment with dependencies installed, run

    python -m unittest discover
    python evaluate.py
    python evaluate.py --live --repeats 3

Evaluation always compares both planners. Each trial uses 50 conversations per planner across six categories. Three trials give 300 conversations. Results are saved to results/ with unique names. Only run live tests with Ollama available. Check logs for timeouts or unavailable model errors. Time includes all turns per case. Test tickets use a temporary database.

The bundled scripted run passed 45/50 original and 50/50 verified. Cases 41–43 deliberately inject stale policy calls and 44–45 contain multiple IDs. This controlled simulation uses allowed actions and favors constrained decisions. It cannot estimate real model accuracy. Each turn checks a reply prefix or ticket marker and policy lookup presence. Review traces manually for wrong IDs, unnecessary tools or unsupported explanations. No live results included.

planner.py is the original action loop. verified.py restricts tool choices for recognized requests, often to one action. It retries invalid proposals once per step and escalates after two. Network errors retain the original error response. Unknown wording can bypass restrictions. Mixed requests, corrections and ambiguous follow-ups remain limitations. The app uses synthetic orders, local SQLite and no actual refunds or external ticket delivery. Use sample data only. No authentication. Keep this app local.
