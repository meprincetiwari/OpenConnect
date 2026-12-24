POLLS = {}
LAST_VOTES = {}


def remember_poll(result):

    poll = (result or {}).get("result", {}).get("poll")

    if not poll:
        return

    POLLS[poll["id"]] = {
        "question": poll["question"],
        "options": [
            option["text"]
            for option in poll["options"]
        ]
    }


def poll_response(answer):

    poll_id = answer.get("poll_id")

    poll = POLLS.get(poll_id)

    if not poll:
        return None

    indices = answer.get("option_ids", [])

    if any(
        not isinstance(index, int)
        or index < 0
        or index >= len(poll["options"])
        for index in indices
    ):
        return None

    options = [
        poll["options"][index]
        for index in indices
    ]

    signature = tuple(sorted(indices))

    if LAST_VOTES.get(poll_id) == signature:
        return None

    LAST_VOTES[poll_id] = signature

    return format_vote(poll["question"], options)


def format_vote(question, options):

    selected = ", ".join(options) if options else "Vote withdrawn"

    return f"Poll response\n{question}\n\n{selected}"


def clear_polls():

    POLLS.clear()
    LAST_VOTES.clear()
