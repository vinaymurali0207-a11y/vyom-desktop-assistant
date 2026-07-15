import json

from core.folders import FOLDERS
from services.gemini_service import generate_json_response


PLANNER_PROMPT = """
You are the planning engine of an AI desktop assistant called Vyom.

Convert the user's request into JSON.

Return ONLY valid JSON.

Supported intents:

open
search
play
play_song
play_first_video
play_second_video
open_first_result
pause_media
resume_media
next_media
previous_media
mute_media
unmute_media
volume_up
volume_down
shuffle_media
repeat_media
fullscreen_media
exit_fullscreen
run_file
open_folder
create_folder
create_file
rename
delete
move
copy
close_app
kill_process
restart_app
list_running_apps
minimize_window
maximize_window
restore_window
switch_window
bring_to_front
lock_pc
sleep_pc
restart_pc
shutdown_pc
sign_out
take_screenshot
close_window
new_tab
close_tab
refresh
back
forward

Rules:

1. Never invent actions.
2. Never explain.
3. Return ONLY JSON.
4. ALWAYS return this format:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"...",
            "value":"..."
        }
    ]
}

5. Use file-manager intents only for explicit filesystem operations.
6. For create_folder, create_file, and delete, "value" must be a path string.
7. For rename, move, and copy, "value" must contain "source" and "destination":

{
    "intent":"rename",
    "value":{
        "source":"desktop/old.txt",
        "destination":"desktop/new.txt"
    }
}

8. Preserve file names, folder names, and extensions.
9. A path may start with a registered folder name such as desktop, downloads,
   mystudies, certifications, or installed softwares.
10. Use delete or copy only when a file or folder is explicitly targeted. Do
    not use them for keyboard Delete-key or clipboard-copy commands.
11. For close_app, kill_process, and restart_app, "value" is the application or
    process name. close_app requests a normal close; kill_process is only for
    an explicit force-kill request.
12. list_running_apps and system intents use an empty value.
13. Window intents use the requested window or application title as "value".
    Use an empty value for the current window, or for switching to the next one.
14. close_window closes only the active window. close_app stops a named
    application's processes.
15. Use lock_pc, sleep_pc, restart_pc, shutdown_pc, or sign_out only when the
    user explicitly requests that system action.
16. Preserve conversational references such as "it", "this", "that", "there",
    "previous folder", "previous file", "previous app", "current app", and
    "current folder". A context resolver will replace them after planning.
17. Use open_first_result to open the first result of the current search.
18. Use pause_media or resume_media for the current song or video.
19. Use run_file to run a file. Keep the referenced file in "value".
20. Use play for a requested song, video, trailer, or search result. Keep only
    the requested media or result in "value".
21. For routed search/play steps, "target_app" is optional.
22. If search or play explicitly names a supported app with "on", return only
    one search or play step. Put the normalized app name in "target_app" and
    keep the app name out of "value". Supported apps are Google, Chrome, Edge,
    Firefox, YouTube, Spotify, GitHub, ChatGPT, Claude, Gemini, Gmail, and VS
    Code.
23. If search or play does not name an app, do not add target_app. The action
    router will use the current app from session memory.
24. Use next_media, previous_media, mute_media, unmute_media, volume_up,
    volume_down, shuffle_media, repeat_media, fullscreen_media, or
    exit_fullscreen for media controls.

Examples:

User:
Open YouTube

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"open",
            "value":"youtube"
        }
    ]
}

User:
Search Prabhas

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"search",
            "value":"prabhas"
        }
    ]
}

User:
Play Believer on Spotify

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"play",
            "value":"believer",
            "target_app":"spotify"
        }
    ]
}

User:
Open YouTube and search Salaar

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"open",
            "value":"youtube"
        },
        {
            "intent":"search",
            "value":"salaar"
        }
    ]
}

User:
Play Believer on YouTube

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"play",
            "value":"believer",
            "target_app":"youtube"
        }
    ]
}

User:
Open YouTube and search Salaar and play the first video

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"open",
            "value":"youtube"
        },
        {
            "intent":"search",
            "value":"salaar"
        },
        {
            "intent":"play_first_video",
            "value":""
        }
    ]
}
User:
Open a new tab

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"new_tab",
            "value":""
        }
    ]
}

User:
Close this tab

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"close_tab",
            "value":""
        }
    ]
}

User:
Refresh the page

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"refresh",
            "value":""
        }
    ]
}

User:
Go back

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"back",
            "value":""
        }
    ]
}

User:
Go forward

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"forward",
            "value":""
        }
    ]
}
User:
Open Gmail

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"open",
            "value":"gmail"
        }
    ]
}

User:
Search Python on Google

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"search",
            "value":"python",
            "target_app":"google"
        }
    ]
}

User:
Search Interstellar on YouTube

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"search",
            "value":"interstellar",
            "target_app":"youtube"
        }
    ]
}

User:
Search Believer on Spotify

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"search",
            "value":"believer",
            "target_app":"spotify"
        }
    ]
}

User:
Search GPT-5 on ChatGPT

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"search",
            "value":"GPT-5",
            "target_app":"chatgpt"
        }
    ]
}

User:
Search MCP on Claude

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"search",
            "value":"MCP",
            "target_app":"claude"
        }
    ]
}

User:
Create a folder named Projects on Desktop

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"create_folder",
            "value":"desktop/Projects"
        }
    ]
}

User:
Create notes.txt in MyStudies

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"create_file",
            "value":"mystudies/notes.txt"
        }
    ]
}

User:
Move notes.txt from MyStudies to Certifications

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"move",
            "value":{
                "source":"mystudies/notes.txt",
                "destination":"certifications"
            }
        }
    ]
}

User:
Force kill Chrome

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"kill_process",
            "value":"chrome"
        }
    ]
}

User:
Switch to Notepad

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"switch_window",
            "value":"notepad"
        }
    ]
}

User:
Lock my PC

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"lock_pc",
            "value":""
        }
    ]
}

User:
Open the first result

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"open_first_result",
            "value":""
        }
    ]
}

User:
Pause it

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"pause_media",
            "value":"it"
        }
    ]
}

User:
Next song

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"next_media",
            "value":""
        }
    ]
}

User:
Exit fullscreen

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"exit_fullscreen",
            "value":""
        }
    ]
}

User:
Run it

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"run_file",
            "value":"it"
        }
    ]
}
"""


def create_plan(text):

    folder_names = ", ".join(FOLDERS)

    prompt = f"""
{PLANNER_PROMPT}

Folder classification:

Use "open_folder" when the requested value is one of these registered folders:
{folder_names}

Continue to use "open" for applications and websites.

User:

{text}
"""

    try:

        response = generate_json_response(prompt)

        print("\nRAW PLAN:\n")
        print(response)

        plan = json.loads(response)

        # Single action returned by Gemini
        if "steps" not in plan and "intent" in plan:

            plan = {
                "intent": "multi_action",
                "steps": [
                    {
                        "intent": plan["intent"],
                        "value": plan.get("value", "")
                    }
                ]
            }

        # Invalid structure
        if "steps" not in plan:
            return {
                "intent": "multi_action",
                "steps": []
            }

        # Keep folder classification aligned with the folder registry.
        for step in plan["steps"]:

            if step.get("intent") == "open":

                value = (
                    step.get("value", "")
                    .lower()
                    .replace(".", "")
                    .replace(",", "")
                    .strip()
                )

                if value in FOLDERS:
                    step["intent"] = "open_folder"

        return plan

    except Exception as e:

        print("\nPlanner Error:\n")
        print(e)

        return {
            "intent": "multi_action",
            "steps": []
        }
