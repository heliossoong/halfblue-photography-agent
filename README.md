# HalfBlue

HalfBlue helps photographers plan a shoot around the available light and gear, then decide what to change after a trial shot.

[Run the local replay](#run-the-local-replay) · [Engineering decisions](docs/engineering.md) · [Historical evaluation](#historical-evaluation)

## Campus sunset

<table>
  <thead>
    <tr>
      <th width="33%" align="center">17:37 · Tight trial</th>
      <th width="33%" align="center">17:48 · Wide trial</th>
      <th width="33%" align="center">17:53 · Retake</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td align="center">
        <a href="demo/native/data/recording_histories/images/A02.jpg"><img src="assets/campus/tight-trial.jpg" width="248" alt="Campus spire in a tight sunset frame"></a>
      </td>
      <td align="center">
        <a href="demo/native/data/recording_histories/images/A03.jpg"><img src="assets/campus/wide-trial.jpg" width="248" alt="Wider view of the pink cloud band above the campus"></a>
      </td>
      <td align="center">
        <a href="demo/native/data/recording_histories/images/A04.jpg"><img src="assets/campus/retake.jpg" width="248" alt="Lit sports field beneath the late sunset"></a>
      </td>
    </tr>
  </tbody>
</table>

The scripted review picks the wide trial to keep the pink cloud band in frame. It suggests lining up the stands with the camera grid and lowering exposure slightly to hold sky detail. In the later photograph the field lights are on and the sky has changed color. The photos document the outing, and the script illustrates what to try before the next frame.

## The team

Our seven-person course team built two workflows. **Plan** suggests a place, shooting window, and steps based on the light and gear. **Review** uses a trial photo and any available plan context to suggest the next adjustment. Streamlit presents both workflows. Python resolves locations, manages state, and validates the structured responses from Dify. PostgreSQL stores profiles and conversations.

A park request once stopped before reaching Dify because the map provider returned the full official name. The team added place-type and parent checks to resolve the park while asking for clarification when results remained ambiguous. The team also batched two PostgreSQL reads to reduce network waits while preserving a fresh snapshot after the authorization lock. [See the decisions and their trade-offs](docs/engineering.md).

## My contribution

I led product decisions and defined the photography rules and conversation flow. I scoped the MVP around one evening outing because golden hour, sunset, and blue hour are close enough to plan together. I capped trial feedback at two changes so a photographer could try them immediately with the gear on hand. The campus script illustrates that rule with framing and exposure adjustments.

I reviewed the home screen, gear picker and plan revision flow. For deployment I approved checks for a non-author review, CI on the revision under review, and a configuration template free of credentials. During a Mock smoke test I checked that the goal and gear carried over from the plan into trial feedback and that clearing the goal removed the previous result.

## Historical evaluation

| Check | What the team observed |
| --- | --- |
| Phone pilot · December 5, 2026 | Four of five external photographers independently planned a silhouette, moved the end time earlier, reviewed a shared trial photo and explained a source and its limits. Four respondents rated usefulness at a median of **4.5/5**. One participant withdrew at the first-action step after receiving a verbal prompt. |
| First-attempt acceptance · December 4, 2026 | **13 delivered, 5 useful fallbacks, 1 partial, 1 failed** across 16 live and 4 controlled tasks. One controlled wind case ran on a later date than specified. On the original date criterion, **17 met the criteria, 1 was untested, 1 partial, 1 failed**. |
| PostgreSQL latency · isolated setup | Median time to open saved history was **722.9 ms → 545.0 ms** with 84 synthetic messages, 80 ms of injected latency and five runs per variant. The measurement includes application work. Hosted end-to-end latency was unmeasured. |

In the partial Review result, the advice suggested moving without checking footing or nearby traffic. In the failed Plan test, malformed JSON was rejected, but the page stayed in its loading state and offered no retry. The pilot and acceptance figures come from the team's course report and describe the historical builds under the stated conditions.

## Run the local replay

The replay uses the original Streamlit interface and two fixed classroom conversations in Chinese. Campus Sunset pairs real trial shots with scripted feedback. Park Portraits uses eight illustrations to show the opening composition, three portrait styles and four moments in the scripted shoot. The illustrations show framing, pose and light direction. Comments about exposure, focus and fine detail belong to the scripted classroom dialogue. The lighting diagrams show where the camera, subject and sun are positioned. The landing page uses simulated weather, and the fixed planning cards refer to a dated forecast archive.

Use Python 3.12. The [dependency lock](demo/native/requirements.lock) pins the macOS Apple Silicon build tested with Streamlit 1.67.0. From the repository root, create a virtual environment outside the checkout.

```sh
python3.12 -m venv ../hb-env
source ../hb-env/bin/activate
cd demo/native
python -m pip install \
  --require-hashes \
  -r requirements.lock
cd ../..
python -B -m unittest \
  discover -s tests -v
python -B demo/launch.py
```

Installation needs a package index or a local wheel cache. On other platforms, try `python -m pip install -r requirements.txt` from `demo/native` to install the [direct dependencies](demo/native/requirements.txt) in place of the locked install. That path is untested. After installation, the tests and replay run offline without login, API keys, a database or a model.

Open [127.0.0.1:8612](http://127.0.0.1:8612/). Scroll down to **最近对话** (Recent Conversations), choose **港中大晚霞** (Campus Sunset) and scroll up to the paired trial shots. Look for the wider-frame recommendation and the exposure adjustment. Try asking for an 18:20 start. You should see a replay notice and the original 17:25–17:55 plan. Refresh to reopen the case, then use the home icon to select **陌上花人像** (Park Portraits). Compare the lower-right corner in the illustrated first trial and retake to see how a change in position moves the photographer’s shadow out of frame. Select a photo or illustration to see the full frame and caption.

Only use sample inputs. New images (JPEG, PNG or WebP) are previewed locally for the session. Documents are excluded. The browser stores gear, ratings and preferences locally. Reloading immediately after a click can interrupt a pending save. If storage is unavailable, you can still read both cases. Stop the server with Ctrl+C.

[Credits and data sources](CREDITS.md)

Codex assisted with the team's interface implementation, mobile editor, tests and documentation, as well as the replay adaptation, composition illustrations, regression checks and case-study writing.
