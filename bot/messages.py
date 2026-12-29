"""Telegram interface text. The agent follows the language of the conversation."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Messages:
    hello: str
    private: str
    got_photo: str
    unsupported: str
    bad_picture: str
    too_big: str
    limit_reached: str
    failed: str


EN = Messages(
    hello="Hi! Tell me which meme you are looking for, or what to write on it. "
          "You can send photos too, to put them in the meme.",
    private="This bot is private. Your Telegram ID is {user_id}.",
    got_photo="Got it. What should I do with it?",
    unsupported="I can only read text and photos.",
    bad_picture="I can't read that picture. Try sending it as a photo.",
    too_big="That picture is bigger than 20 MB.",
    limit_reached="You reached today's limit. Try again tomorrow.",
    failed="Sorry, something went wrong. Try again in a moment.",
)

IT = Messages(
    hello="Ciao! Dimmi che meme cerchi o cosa vuoi scriverci. "
          "Puoi anche mandarmi delle foto da inserire nel meme.",
    private="Questo bot è privato. Il tuo ID Telegram è {user_id}.",
    got_photo="Ricevuto! Cosa vuoi che faccia con la foto?",
    unsupported="Posso leggere solo messaggi di testo e foto.",
    bad_picture="Non riesco a leggere questa immagine. Prova a mandarla come foto.",
    too_big="Questa immagine supera i 20 MB.",
    limit_reached="Hai raggiunto il limite di oggi. Riprova domani.",
    failed="Qualcosa è andato storto. Riprova tra poco.",
)


def messages_for(language_code: str | None) -> Messages:
    language = (language_code or "").lower().split("-", 1)[0]
    return IT if language == "it" else EN
