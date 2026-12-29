"""Short callback IDs. The actual choices live in the private chat."""
from telegram import InlineKeyboardButton, InlineKeyboardMarkup


def welcome(ui):
    return InlineKeyboardMarkup([[
        InlineKeyboardButton(ui.examples_button, callback_data="examples"),
        InlineKeyboardButton(ui.help_button, callback_data="help"),
    ], [InlineKeyboardButton(ui.random_button, callback_data="random")]])


def surprise(ui):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(ui.another_button, callback_data="another"),
         InlineKeyboardButton(ui.use_button, callback_data="pick:1")],
        [InlineKeyboardButton(ui.invent_button, callback_data="invent")],
    ])


def gallery(ui):
    return InlineKeyboardMarkup([[InlineKeyboardButton(ui.forget_button, callback_data="forget")]])


def feedback(ui, url):
    return InlineKeyboardMarkup([[InlineKeyboardButton(ui.feedback_button, url=url)]])


def templates(ui, choices):
    count = len(choices.templates)
    rows = [[
        InlineKeyboardButton(ui.use_button if count == 1 else str(i), callback_data=f"pick:{i}")
        for i in range(1, count + 1)
    ]]
    if choices.remaining:
        rows.append([InlineKeyboardButton(ui.more_button, callback_data="more")])
    return InlineKeyboardMarkup(rows)


def meme(ui):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(ui.edit_button, callback_data="edit"),
         InlineKeyboardButton(ui.change_button, callback_data="change")],
        [InlineKeyboardButton(ui.variant_button, callback_data="variant")],
        [InlineKeyboardButton(ui.download_button, callback_data="download")],
    ])
