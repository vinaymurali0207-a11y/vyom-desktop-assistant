import json
import logging

from core.folders import FOLDERS
from core.command_validation import (
    is_casual_utterance,
    is_explicit_search_request,
    normalize_command_text,
)


logger = logging.getLogger(__name__)


async def generate_json_response(prompt):
    """Load the optional model client only when a plan is actually needed."""
    from services.gemini_service import generate_json_response as generate

    return await generate(prompt)

MIN_COMMAND_CONFIDENCE = 0.75

SUPPORTED_INTENTS = {
    "open", "open_browser", "close_browser", "open_url", "get_current_url",
    "get_page_title", "search", "play", "play_song", "play_first_video",
    "play_second_video", "open_first_result", "open_result", "read_results",
    "read_titles", "read_urls", "pause_media", "resume_media", "next_media",
    "previous_media", "mute_media", "unmute_media", "volume_up", "volume_down",
    "shuffle_media", "repeat_media", "fullscreen_media", "exit_fullscreen",
    "read_current_video_title", "read_current_song", "new_chat", "type_prompt",
    "submit_prompt", "read_latest_response", "continue_conversation",
    "open_repository", "search_issues", "search_pull_requests", "open_first_email",
    "compose_email", "reply_email", "archive_email", "delete_email", "run_file",
    "open_folder", "create_folder", "create_file", "rename", "delete_file",
    "delete", "delete_folder", "move", "copy", "open_file", "search_file", "search_folder",
    "read_file", "write_file", "append_text", "get_file_info", "close_app",
    "kill_process", "restart_app", "list_running_apps", "minimize_window",
    "maximize_window", "restore_window", "switch_window", "bring_to_front",
    "lock_pc", "sleep_pc", "restart_pc", "shutdown_pc", "sign_out",
    "cancel_shutdown",
    "take_screenshot", "close_window", "new_tab", "close_tab", "switch_tab",
    "refresh", "back", "forward", "keyboard_copy", "keyboard_paste",
    "keyboard_cut", "keyboard_undo", "keyboard_redo", "keyboard_save",
    "keyboard_save_as", "keyboard_select_all", "keyboard_find", "keyboard_replace",
    "keyboard_print", "keyboard_new", "keyboard_delete", "keyboard_backspace",
    "keyboard_enter", "keyboard_escape", "keyboard_tab", "keyboard_shift_tab",
    "keyboard_home", "keyboard_end", "keyboard_page_up", "keyboard_page_down",
    "keyboard_caps_lock", "keyboard_num_lock", "keyboard_scroll_lock",
    "keyboard_insert", "keyboard_alt_tab", "keyboard_win_tab", "keyboard_alt_f4",
    "keyboard_ctrl_shift_esc", "keyboard_win_key", "clear_text", "read_clipboard",
    "clear_clipboard", "clipboard_history", "type_text", "press_key", "hotkey",
    "snap_window", "new_window", "open_downloads_page", "open_history_page",
    "open_bookmarks", "open_incognito", "region_screenshot", "window_screenshot",
    "open_latest_screenshot", "copy_screenshot", "hibernate_pc", "monitor_off",
    "duplicate", "recent_files", "empty_recycle_bin", "set_volume",
    "brightness_up", "brightness_down", "set_brightness",
    "keyboard_backlight_on", "keyboard_backlight_off", "keyboard_backlight_up",
    "keyboard_backlight_down", "keyboard_backlight_toggle", "keyboard_backlight_set",
    "clarification",
}

_COMMAND_CUES = {
    "open": ("open", "launch", "start"),
    "open_browser": ("open", "launch", "start"),
    "open_url": ("open", "visit", "go to"),
    "search": ("search", "google", "look up", "find information", "find info"),
    "play": ("play",),
    "play_song": ("play",),
    "brightness_up": ("brightness", "brighter"),
    "brightness_down": ("brightness", "dimmer", "darker"),
    "set_brightness": ("brightness",),
    "set_volume": ("volume",),
}


PLANNER_PROMPT = """
You are the planning engine of an AI desktop assistant called Vyom.

Convert the user's request into JSON.

Return ONLY valid JSON.

Supported intents:

open
open_browser
close_browser
open_url
get_current_url
get_page_title
search
play
play_song
play_first_video
play_second_video
open_first_result
open_result
read_results
read_titles
read_urls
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
read_current_video_title
read_current_song
new_chat
type_prompt
submit_prompt
read_latest_response
continue_conversation
open_repository
search_issues
search_pull_requests
open_first_email
compose_email
reply_email
archive_email
delete_email
run_file
open_folder
create_folder
create_file
rename
delete_file
delete_folder
move
copy
open_file
search_file
search_folder
read_file
write_file
append_text
get_file_info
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
cancel_shutdown
take_screenshot
close_window
new_tab
close_tab
switch_tab
refresh
back
forward
keyboard_copy
keyboard_paste
keyboard_cut
keyboard_undo
keyboard_redo
keyboard_save
keyboard_save_as
keyboard_select_all
keyboard_find
keyboard_replace
keyboard_print
keyboard_new
keyboard_delete
keyboard_backspace
keyboard_enter
keyboard_escape
keyboard_tab
keyboard_shift_tab
keyboard_home
keyboard_end
keyboard_page_up
keyboard_page_down
keyboard_caps_lock
keyboard_num_lock
keyboard_scroll_lock
keyboard_insert
keyboard_alt_tab
keyboard_win_tab
keyboard_alt_f4
keyboard_ctrl_shift_esc
keyboard_win_key
keyboard_backlight_on
keyboard_backlight_off
keyboard_backlight_up
keyboard_backlight_down
keyboard_backlight_toggle
keyboard_backlight_set
clear_text
read_clipboard
clear_clipboard
clipboard_history
type_text
press_key
hotkey
snap_window
new_window
open_downloads_page
open_history_page
open_bookmarks
open_incognito
region_screenshot
window_screenshot
open_latest_screenshot
copy_screenshot
hibernate_pc
monitor_off
duplicate
recent_files
empty_recycle_bin
set_volume
brightness_up
brightness_down
set_brightness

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
6. For create_folder, create_file, open_file, open_folder, delete_file, delete_folder, read_file, get_file_info, search_file, search_folder, "value" must be a path or name string.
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
25. Use open_browser only for Chrome or Edge. Put "chrome" or "edge" in
    "value".
26. Use close_browser for "close browser" or closing the current browser.
27. Use open_url when the user asks to open a URL. Preserve the full URL in
    "value".
28. Use get_current_url for questions like "what is the current URL".
29. Use get_page_title for questions like "what page am I on".
30. Use switch_tab for switching browser tabs. Use an empty value for the
    next tab unless the user specifies a tab number or previous tab.
31. Use read_results, read_titles, read_urls, open_first_result, or
    open_result for Google search result inspection and opening.
32. Use read_current_video_title only for the current YouTube video title.
33. Use read_current_song only for the current Spotify song.
34. Use new_chat, type_prompt, submit_prompt, read_latest_response, or
    continue_conversation for ChatGPT, Claude, or Gemini conversations. Put the
    app in target_app when explicitly named.
35. Use open_repository, search_issues, and search_pull_requests for GitHub.
36. Use open_first_email, compose_email, reply_email, archive_email, and
    delete_email for Gmail. For compose_email, "value" may contain "to",
    "subject", and "body".
37. For write_file and append_text, "value" must contain "path" and "content", and write_file can also optionally have "overwrite":
    {
        "intent":"write_file",
        "value":{
            "path":"desktop/report.txt",
            "content":"hello",
            "overwrite":true
        }
    }
38. Never map "create_file" or "create_folder" to "move" or "rename" even if the request mentions folders. E.g. "Create file Vinay on desktop" must map to create_file with value "desktop/Vinay".
39. Never map "create_file" to "move" or "rename".
40. Never confuse folder with file. Use "create_folder" to create folders, "create_file" to create files, "delete_folder" to delete folders, and "delete_file" to delete files.
41. Every step must include a numeric "confidence" from 0.0 to 1.0. Use a low confidence when the request is ambiguous.
42. Never emit a desktop action for a greeting, acknowledgement, thanks, farewell, or other casual utterance.
43. Use "brightness_up" for increasing brightness, "brightness_down" for decreasing it, and "set_brightness" for an explicit percentage.
44. Use the "search" intent only when the user explicitly asks to search, Google, look up, or find information. Do not infer a web search from an unclear sentence.
45. If a required argument is missing and cannot be inferred from context, return a single clarification step instead of inventing a value:
    {
        "intent":"clarification",
        "value":"<natural language question to ask the user>",
        "confidence":1.0
    }
    Examples of when to clarify:
    - "Delete file" -> "Which file should I delete?"
    - "Move report.pdf" -> "Where should I move report.pdf?"
    - "Open project" -> "Which project should I open?"
    - "Rename it" with no prior file in context -> "What should I rename it to?"
46. For chained commands joined with 'and', 'then', 'after that', or similar conjunctions, always output multiple ordered steps in the 'steps' array.
    Examples:
    - "Open Chrome and search ChatGPT" -> [open_browser, search]
    - "Create a folder and open it" -> [create_folder, open_folder with value 'it']
    - "Create a file then rename it" -> [create_file, rename with source 'it']
    - "Open Downloads and delete temp.txt" -> [open_folder, delete_file]
47. Preserve pronoun references like "it", "this", "that", "there" exactly as-is in the "value" or "source" field. The context resolver will replace them with the actual item from session memory. Never invent a file or folder name as a substitute.
48. If a user says "Search OpenAI" without a previous browser context, default target_app to "google".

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
Open Chrome

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"open_browser",
            "value":"chrome"
        }
    ]
}

User:
Open Edge

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"open_browser",
            "value":"edge"
        }
    ]
}

User:
Open https://openai.com

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"open_url",
            "value":"https://openai.com"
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
Switch to the previous tab

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"switch_tab",
            "value":"previous"
        }
    ]
}

User:
What is the current URL?

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"get_current_url",
            "value":""
        }
    ]
}

User:
What page am I on?

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"get_page_title",
            "value":""
        }
    ]
}

User:
Close Browser

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"close_browser",
            "value":""
        }
    ]
}

User:
Read the Google result titles

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"read_titles",
            "value":""
        }
    ]
}

User:
Open the third result

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"open_result",
            "value":"3"
        }
    ]
}

User:
Read the current video title

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"read_current_video_title",
            "value":""
        }
    ]
}

User:
Read the current song

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"read_current_song",
            "value":""
        }
    ]
}

User:
New chat on Claude

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"new_chat",
            "value":"",
            "target_app":"claude"
        }
    ]
}

User:
Continue with summarize this

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"continue_conversation",
            "value":"summarize this"
        }
    ]
}

User:
Open repository openai/openai-python

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"open_repository",
            "value":"openai/openai-python",
            "target_app":"github"
        }
    ]
}

User:
Search issues for login bug

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"search_issues",
            "value":"login bug",
            "target_app":"github"
        }
    ]
}

User:
Open first email

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"open_first_email",
            "value":"",
            "target_app":"gmail"
        }
    ]
}

User:
Compose email to alex@example.com about Meeting with body See you tomorrow

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"compose_email",
            "value":{
                "to":"alex@example.com",
                "subject":"Meeting",
                "body":"See you tomorrow"
            },
            "target_app":"gmail"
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
Read file report.txt

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"read_file",
            "value":"report.txt"
        }
    ]
}

User:
Write Hello World to report.txt

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"write_file",
            "value":{
                "path":"report.txt",
                "content":"Hello World",
                "overwrite":true
            }
        }
    ]
}

User:
Append text new notes to notes.txt

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"append_text",
            "value":{
                "path":"notes.txt",
                "content":"new notes"
            }
        }
    ]
}

User:
Search folder AI

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"search_folder",
            "value":"AI"
        }
    ]
}

User:
Get info of Vinay.txt

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"get_file_info",
            "value":"Vinay.txt"
        }
    ]
}

User:
Open file report.txt

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"open_file",
            "value":"report.txt"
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

User:
Delete report.txt

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"delete_file",
            "value":"report.txt"
        }
    ]
}

User:
Delete folder Projects

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"delete_folder",
            "value":"Projects"
        }
    ]
}

User:
Open downloads folder

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"open_folder",
            "value":"downloads"
        }
    ]
}

User:
Copy report.pdf to downloads

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"copy",
            "value":{
                "source":"report.pdf",
                "destination":"downloads"
            }
        }
    ]
}

User:
Rename old.txt to new.txt

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"rename",
            "value":{
                "source":"old.txt",
                "destination":"new.txt"
            }
        }
    ]
}

User:
Search file Vinay

Output:

{
    "intent":"multi_action",
    "steps":[
        {
            "intent":"search_file",
            "value":"Vinay"
        }
    ]
}
"""


async def create_plan(text):
    normalized_text = normalize_command_text(text)

    if is_casual_utterance(text):
        return {
            "intent": "multi_action",
            "steps": [],
        }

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

        response = await generate_json_response(prompt)

        print("\nRAW PLAN:\n")
        print(response)

        plan = json.loads(response)

        # Single action returned by Gemini
        if "steps" not in plan and "intent" in plan:

            single_step = {
                key: value
                for key, value in plan.items()
                if key not in {"intent", "steps"}
            }
            single_step["intent"] = plan["intent"]
            single_step.setdefault("value", "")

            plan = {
                "intent": "multi_action",
                "steps": [single_step]
            }

        # Invalid structure
        if "steps" not in plan or not isinstance(plan["steps"], list):
            return {
                "intent": "multi_action",
                "steps": []
            }

        validated_steps = []

        # Keep folder classification aligned with the folder registry and
        # discard anything that cannot be executed by the existing router.
        for step in plan["steps"]:
            if not isinstance(step, dict):
                continue

            intent = str(step.get("intent", "")).strip()
            if intent not in SUPPORTED_INTENTS:
                logger.warning("Planner returned unsupported intent: %s", intent)
                continue

            if intent == "search" and not is_explicit_search_request(text):
                logger.warning("Rejected implicit search for input: %r", text)
                continue

            step = dict(step)
            confidence = _step_confidence(step, normalized_text)
            step["confidence"] = confidence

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

            validated_steps.append(step)

        plan["steps"] = validated_steps

        return plan

    except Exception:

        print("\nPlanner Error:\n")
        logger.exception("Planner failed")

        return {
            "intent": "multi_action",
            "steps": []
        }


def _model_confidence(step):
    value = step.get("confidence")
    if isinstance(value, bool):
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return max(0.0, min(1.0, value))


def _step_confidence(step, normalized_text):
    """Combine model confidence with a small lexical sanity check."""
    model_value = _model_confidence(step)
    intent = step.get("intent", "")

    # Clarification steps are always fully intentional — bypass lexical check.
    if intent == "clarification":
        return 1.0

    cues = _COMMAND_CUES.get(intent)

    if intent == "search" and is_explicit_search_request(normalized_text):
        lexical_value = 0.95
    elif cues:
        lexical_value = 0.9 if any(cue in normalized_text for cue in cues) else 0.0
    else:
        tokens = intent.replace("_", " ").split()
        lexical_value = 0.85 if any(token in normalized_text for token in tokens) else 0.0

    if model_value is None:
        return lexical_value
    return min(model_value, lexical_value) if lexical_value else 0.0
