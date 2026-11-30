# FieldNote

FieldNote turns short, spoken campus maintenance observations into editable tickets for buildings, classrooms, labs, offices, and shared spaces. The local web app runs React and TypeScript in the browser and FastAPI and the speech models in Python. SQLite stores analyses and confirmed tickets. Original audio is available for playback during the current analysis. SQLite stores analysis metadata and text.

## Copy the code into your own folder

Create a `fieldnote` folder. Extract `fieldnote-source.zip` into its parent, or open the source files and copy their contents using this folder structure.

```text
fieldnote/
  .gitignore
  README.md
  requirements.txt
  requirements-lock.txt
  backend/
    __init__.py          # Empty
    main.py              # FastAPI routes and SQLite storage
    speech.py            # Audio preparation, denoising, Silero VAD, Whisper
    tickets.py           # Rules for drafting ticket fields
  frontend/
    index.html
    package.json
    package-lock.json
    tsconfig.json
    vite.config.ts
    src/
      api.ts             # Typed FastAPI client
      main.tsx           # React screens
      style.css
  evaluation/
    __init__.py          # Empty
    recordings-template.csv
    run.py
  demo/
    campus-ac.wav
    quiet.wav
    noisy.wav
    silent.wav
    corrupt.wav
```

Use Python 3.11 and Node.js 22.12 or newer. The Windows test environment used Python 3.11.9 and Node 24.20.0. The lockfiles record the tested dependency versions.

## Start it on Windows

Open PowerShell inside `fieldnote`. The first setup needs internet to download packages and the public Whisper model. On a fresh Windows setup, if CTranslate2 or ONNX Runtime reports a missing DLL, install the official Microsoft Visual C++ Redistributable for x64 from its [Microsoft download page](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist).

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
$env:HF_HUB_DISABLE_XET = '1'
.\.venv\Scripts\python.exe -m backend.speech
$env:HF_HUB_OFFLINE = '1'
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8765
```

Open a second PowerShell terminal inside `fieldnote`.

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open [FieldNote](http://127.0.0.1:5173/) in a browser. FastAPI also provides [API documentation](http://127.0.0.1:8765/docs). Keep both terminals running. Once the model is downloaded, the speech demo works locally with `HF_HUB_OFFLINE=1`. If a port is occupied, Vite prints an error. When changing the backend port, update the target in `frontend/vite.config.ts` too.

For a production frontend build, run `npm.cmd run build` inside `frontend`.

## Demo sequence

1. Upload `demo/campus-ac.wav`, or record “Both ACs in Block F, Room 115, are not working.” Use **Analyze recording** and show the transcript, speech timeline, and draft fields. The draft should suggest Block F, Room 115, two AC units, and HVAC if Whisper recognizes the words. The site asks for permission when you start a microphone recording.
2. Correct a draft field, save the ticket, reopen it under **Report history**, and export its JSON. Try another type of report, such as “The sink in the library washroom is leaking” or “There is a spill in the cafeteria.” Use `demo/quiet.wav` to show that lab equipment reports also work.
3. Upload `demo/noisy.wav` with **Reduce background noise** enabled and play both audio versions. The demo speech is synthetic Windows speech. The noisy clip has simulated background noise.
4. Select `demo/quiet.wav`, `demo/silent.wav`, and `demo/corrupt.wav` together. Expect one success and two specific error messages. `corrupt.wav` is intentionally invalid.

## Speech design

- **Input.** Audio-only WAV, MP3, WebM/WebA, Ogg, M4A, or MP4. FieldNote validates the decoded format, channels, sample rate, and duration. It accepts mono or stereo recordings from 0.5 to 30 seconds and limits file size to 12 MiB. PyAV prepares a separate 16 kHz mono analysis signal.
- **Enhancement and detection.** Optional spectral gating uses `noisereduce` on the prepared audio. Silero VAD returns time intervals for speech and rejects recordings where no speech is detected. The complement of the speech intervals represents non-speech. The UI shows both along the timeline.
- **Recognition.** faster-whisper runs `base.en` on CPU with INT8. It transcribes the full prepared audio once speech is detected, which keeps timestamps on the original timeline. It uses beam search and campus vocabulary hints such as “washroom” and “circuit breaker.” These are hints to the English recognizer. Timestamps and transcripts can still contain errors.
- **Ticket.** Python patterns propose a campus location, equipment or fixture, quantity when stated, issue description, and category. The categories cover HVAC, electrical, plumbing, facilities, hardware, software, and network, with `Uncategorized` for unrecognized examples. Location and issue are required when saving a ticket. Equipment is optional so reports about areas, such as spills, can be saved. The user reviews every draft against the original transcript. The category logic uses rules.
- **Results.** Each successful upload gets a unique analysis ID. SQLite stores the transcript, segments, metadata, timings, and any confirmed ticket. Each file in a selected batch receives its own result and successful analyses remain in history. JSON exports omit audio. Keep the `.fieldnote` folder private because it contains local transcripts and tickets.
- **Report history.** Search by location, equipment, issue, file name, or report ID. Category and status filters combine with the search. Saved reports use confirmed ticket fields and drafts use their suggested fields.
- **Transcript review.** If recognition misses a word, open **Correct transcript**, edit the text, and click **Update draft**. The reviewed text is stored separately. The original ASR text and timestamps remain available for playback and evaluation. Review and save any updated ticket fields in the ticket form.
- **Location codes.** For letter and room codes, try “Block Foxtrot, room one one five.” A short recognition prompt describes the spoken code format and lists all letters. The draft can interpret phonetic letters and digits spoken individually. If the transcript mentions a block, building, or wing and the location omits its code, the ticket form flags it for review.

## Course evaluation

Copy `evaluation/recordings-template.csv` to `evaluation/recordings.csv`. Record the 18 scripts with permission using a recording app such as Windows Sound Recorder. Place audio in `evaluation/recordings/`. Match each filename and extension to the manifest. Listen to each recording and change the reference text to what the speaker actually said. Include quiet and fan-noise conditions, and keep the 10 test recordings separate until settings are chosen. The bundled synthetic demo clips are for checking the app workflow.

In the project root, with the model downloaded, run the validation comparison, then run the held-out test after choosing settings.

```powershell
$env:HF_HUB_OFFLINE = '1'
.\.venv\Scripts\python.exe -m evaluation.run evaluation/recordings.csv --split validation --out .fieldnote/validation.json
.\.venv\Scripts\python.exe -m evaluation.run evaluation/recordings.csv --split test --out .fieldnote/test.json
```

Include HVAC, plumbing, electrical, and shared-space examples if you want to evaluate the broader campus use case. The script applies both configurations to the same recordings with a warmed model. It reports word error rate (WER), time, real-time factor, speech intervals, and success or failure per recording. WER lowercases text and removes punctuation. A spoken number written as words in one transcript and digits in the other may count as an error. Failed recognitions count as empty predictions in corpus WER. Use two timeline screenshots, inspect at least five actual transcription or pipeline failures, and include the results and limitations in your presentation. The course brief describes a customer-support use case, so check that campus maintenance is accepted as an alternative domain.

### Campus recording results

FieldNote was evaluated on 18 short campus maintenance recordings with references checked against what was spoken. Both settings used Whisper `base.en` on CPU with INT8. Each setting processed all clips in each split.

| Split | Clips | WER with noise reduction off | WER with noise reduction on |
|---|---:|---:|---:|
| Development | 3 | 18.2% | 18.2% |
| Validation | 5 | 39.2% | 43.1% |
| Final test | 10 | 17.6% | 18.6% |

Validation favored leaving noise reduction off by default. On the final test, it averaged 2.35 seconds of processing per clip with noise reduction off and 2.43 seconds with it on. The final WER difference was one word edit across 102 reference words. Location, equipment, and category all matched the expected fields in 7 of 10 final test clips with either setting. This field check did not score the issue description.

Recognition errors included “tab” for “tap” and “brain” for “drain,” which left the equipment and category unresolved. “Block goals” omitted the block code from the elevator draft, and “proper jam” reached the printer issue description. The extra “a” in “a broken glass” changed the transcript score while the location and category were still correct. Transcript review lets the reporter fix these errors before confirming the ticket.
