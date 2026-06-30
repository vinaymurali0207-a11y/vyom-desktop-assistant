import json

from services.gemini_service import generate_json_response


PLANNER_PROMPT = """
You are the planning engine of an AI desktop assistant called Vyom.

Convert the user's request into JSON.

Return ONLY valid JSON.

Supported intents:

open
search
play_song
play_first_video
play_second_video
open_folder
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
            "intent":"open",
            "value":"spotify"
        },
        {
            "intent":"play_song",
            "value":"believer"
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
            "intent":"open",
            "value":"google"
        },
        {
            "intent":"search",
            "value":"python"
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
            "intent":"open",
            "value":"youtube"
        },
        {
            "intent":"search",
            "value":"interstellar"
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
            "intent":"open",
            "value":"spotify"
        },
        {
            "intent":"search",
            "value":"believer"
        }
    ]
}
"""


def create_plan(text):

    prompt = f"""
{PLANNER_PROMPT}

User:

{text}
"""

    try:

        response = generate_json_response(prompt)

        print("\nRAW PLAN:\n")
        print(response)

        plan = json.loads(response)

        # Already correct
        if "steps" in plan:
            return plan

        # Single action returned by Gemini
        if "intent" in plan:

            return {
                "intent": "multi_action",
                "steps": [
                    {
                        "intent": plan["intent"],
                        "value": plan.get("value", "")
                    }
                ]
            }

        # Invalid structure
        return {
            "intent": "multi_action",
            "steps": []
        }

    except Exception as e:

        print("\nPlanner Error:\n")
        print(e)

        return {
            "intent": "multi_action",
            "steps": []
        }