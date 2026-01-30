import logging
import sys

from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    filters,
)

from tg import (
    start,
    setname,
    queue,
    take,
    accept,
    button_handler,
    error_handler,
)
from config import BOT_TOKEN


logger = logging.getLogger("terka_bot")


def setup_logging():


    # ---------------- логи ---------------- #


    logger.setLevel(logging.INFO)

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(logging.INFO)

    formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
    handler.setFormatter(formatter)

    logger.handlers = [handler]

    # Уменьшаем уровень логирования для внешних библиотек
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("aiohttp").setLevel(logging.WARNING)
    logging.getLogger("telegram").setLevel(logging.WARNING)
    logging.getLogger("telegram.ext").setLevel(logging.WARNING)


def main():


    # ---------------- запуск ---------------- #

    setup_logging()

    try:
        app = ApplicationBuilder().token(BOT_TOKEN).build()

        app.add_handler(CommandHandler("start", start))
        app.add_handler(CommandHandler("setname", setname))
        app.add_handler(CommandHandler("queue", queue))
        app.add_handler(CommandHandler("take", take))
        app.add_handler(CommandHandler("accept", accept))


        # ---------------- обработчик кнопок ---------------- #


        app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, button_handler))

        app.add_error_handler(error_handler)

        logger.info("бот запущен")
        app.run_polling()
    except Exception as e:
        logger.exception(f"ошибка при запуске бота: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
