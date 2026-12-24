from collections import OrderedDict


WA_TO_TG = OrderedDict()

MAX_MESSAGES = 10000


def register_message(whatsapp_id, telegram_id):

    if not whatsapp_id or not telegram_id:
        return

    WA_TO_TG[str(whatsapp_id)] = int(telegram_id)

    WA_TO_TG.move_to_end(str(whatsapp_id))

    while len(WA_TO_TG) > MAX_MESSAGES:
        WA_TO_TG.popitem(last=False)


def register_result(whatsapp_id, result):

    if not isinstance(result, dict):
        return

    message = result.get("result", result)

    if isinstance(message, dict):

        register_message(
            whatsapp_id,
            message.get("message_id")
        )


def telegram_message_id(whatsapp_id):

    return WA_TO_TG.get(str(whatsapp_id))


def clear_messages():

    WA_TO_TG.clear()


def whatsapp_message_id(telegram_id):

    if telegram_id is None:
        return None

    for wa_id, tg_id in reversed(WA_TO_TG.items()):

        if tg_id == int(telegram_id):
            return wa_id

    return None
