import logging
import asyncio
from datetime import datetime, timedelta

from telegram import Update, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import ContextTypes, MessageHandler, filters

from db import User, Queue, PendingAccept, get_db
from config import TERKA_DURATION, ACCEPT_TIMEOUT

logger = logging.getLogger("terka_bot")

# ---------------- словарь для отслеживания пользователей ожидающих ввода имени ---------------- #


waiting_for_name = {}



# ---------------- освобождение терки после использования ---------------- #


async def schedule_release(app, user_id):

    await asyncio.sleep(TERKA_DURATION)

    db = get_db()
    try:
        first = db.query(Queue).order_by(Queue.joined_at).first()
        if not first or first.telegram_id != user_id:
            logger.info(f"Пользователь {user_id} уже не на терке")
            return

        db.delete(first)
        db.commit()
        logger.info(f"Терка освобождена автоматически от пользователя {user_id}")
    except Exception as e:
        db.rollback()
        logger.error(f"Ошибка при освобождении терки: {e}")
    finally:
        db.close()

    try:
        await app.bot.send_message(
            user_id,
            "Вы освободили терку",
            reply_markup=get_keyboard()
        )
    except Exception as e:
        logger.error(f"Ошибка при отправке уведомления пользователю {user_id}: {e}")

    try:
        await offer_next(app)
    except Exception as e:
        logger.error(f"Ошибка при предложении следующему пользователю: {e}")


# ---------------- предлагает терку следущему в очеркди пользователю ---------------- #


async def offer_next(app):

    db = get_db()
    next_user_id = None
    try:
        next_user = db.query(Queue).order_by(Queue.joined_at).first()
        if not next_user:
            logger.info("Очередь завершена")
            return

        next_user_id = next_user.telegram_id

        existing = db.query(PendingAccept).filter(
            PendingAccept.telegram_id == next_user_id
        ).first()
        if existing:
            logger.info(
                f"PendingAccept уже существует для {next_user_id}, пропускаем"
            )
            return

        expires = datetime.utcnow() + timedelta(seconds=ACCEPT_TIMEOUT)
        db.add(PendingAccept(
            telegram_id=next_user_id,
            expires_at=expires
        ))
        db.commit()

        try:
            await app.bot.send_message(
                next_user_id,
                f"Терка освободилась, принять?\n"
                f"Используйте кнопку '✅ Принять терку' (у вас 5 минут)",
                reply_markup=get_keyboard()
            )
            logger.info(f"Предложена терка пользователю {next_user_id}")
        except Exception as e:
            logger.error(f"Ошибка при отправке сообщения пользователю {next_user_id}: {e}")


             # ---------------- делается PendingAccept если не смогли отправить сообщение ---------------- #


            db.rollback()
            pending_to_delete = db.query(PendingAccept).filter(
                PendingAccept.telegram_id == next_user_id
            ).first()
            if pending_to_delete:
                db.delete(pending_to_delete)
                db.commit()
            return

    except Exception as e:
        db.rollback()
        logger.error(f"Ошибка при предложении терки: {e}")
        return
    finally:
        db.close()

    if next_user_id is None:
        return

    await asyncio.sleep(ACCEPT_TIMEOUT)

    db = get_db()
    try:
        pending = db.query(PendingAccept).filter(
            PendingAccept.telegram_id == next_user_id
        ).first()
        if not pending:
            logger.info(f"Пользователь {next_user_id} уже принял или отменил")
            return

        db.delete(pending)
        queue_entry = db.query(Queue).filter(
            Queue.telegram_id == next_user_id
        ).first()
        if queue_entry:
            db.delete(queue_entry)
        db.commit()

        logger.info(f"Пользователь {next_user_id} не принял терку")

        try:
            await app.bot.send_message(
                next_user_id,
                "Вы не успели принять терку",
                reply_markup=get_keyboard()
            )
        except Exception as e:
            logger.error(f"Ошибка при отправке уведомления пользователю {next_user_id}: {e}")

        remaining_count = db.query(Queue).count()
        if remaining_count == 0:
            logger.info("Очередь завершена (последний не принял)")
            return

    except Exception as e:
        db.rollback()
        logger.error(f"Ошибка при обработке истечения таймаута: {e}")
    finally:
        db.close()

    try:
        await offer_next(app)
    except Exception as e:
        logger.error(f"Ошибка при следующем предложении: {e}")


# ---------------- кнопки ---------------- #


def get_keyboard():

    keyboard = [
        [KeyboardButton("📝 Установить имя"), KeyboardButton("📋 Очередь")],
        [KeyboardButton("🎯 Встать в очередь"), KeyboardButton("✅ Принять терку")]
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    logger.info(f"/start от {update.effective_user.id}")
    await update.message.reply_text(
        "Команды:\n"
        "/setname <имя>\n"
        "/queue\n"
        "/take\n"
        "/accept",
        reply_markup=get_keyboard()
    )


async def setname(update: Update, context: ContextTypes.DEFAULT_TYPE):
    logger.info(f"/setname от {update.effective_user.id}")
    user_id = update.effective_user.id
    
    #ожидание ввода имени если нажали кнопку
    if update.message.text == "📝 Установить имя":
        waiting_for_name[user_id] = True
        await update.message.reply_text(
            "Введите ваше имя:",
            reply_markup=get_keyboard()
        )
        return
    
    #если пользователь вводит имя после нажатия кнопки
    if user_id in waiting_for_name:
        name = update.message.text.strip()
        del waiting_for_name[user_id]
        
        if not name:
            await update.message.reply_text(
                "Имя не может быть пустым",
                reply_markup=get_keyboard()
            )
            return

        if len(name) > 20:
            await update.message.reply_text(
                "Имя слишком длинное (максимум 20 символов)",
                reply_markup=get_keyboard()
            )
            return

        db = get_db()
        try:
            user = db.query(User).filter(User.telegram_id == user_id).first()
            if user:
                user.stage_name = name
            else:
                db.add(User(telegram_id=user_id, stage_name=name))
            db.commit()
            await update.message.reply_text(
                f"Имя сохранено: {name}",
                reply_markup=get_keyboard()
            )
        except Exception as e:
            db.rollback()
            logger.error(f"Ошибка при сохранении имени: {e}")
            await update.message.reply_text(
                "Ошибка при сохранении имени",
                reply_markup=get_keyboard()
            )
        finally:
            db.close()
        return
    
     # ---------------- обработка команды /setname с аргументами ---------------- #
    if not context.args:
        waiting_for_name[user_id] = True
        await update.message.reply_text(
            "Введите ваше имя:",
            reply_markup=get_keyboard()
        )
        return

    name = " ".join(context.args).strip()
    if not name:
        await update.message.reply_text(
            "Имя не может быть пустым",
            reply_markup=get_keyboard()
        )
        return

    if len(name) > 20:
        await update.message.reply_text(
            "Имя слишком длинное (максимум 20 символов)",
            reply_markup=get_keyboard()
        )
        return

    db = get_db()
    try:
        user = db.query(User).filter(User.telegram_id == user_id).first()
        if user:
            user.stage_name = name
        else:
            db.add(User(telegram_id=user_id, stage_name=name))
        db.commit()
        await update.message.reply_text(
            f"Имя сохранено: {name}",
            reply_markup=get_keyboard()
        )
    except Exception as e:
        db.rollback()
        logger.error(f"Ошибка при сохранении имени: {e}")
        await update.message.reply_text(
            "Ошибка при сохранении имени",
            reply_markup=get_keyboard()
        )
    finally:
        db.close()


async def queue(update: Update, context: ContextTypes.DEFAULT_TYPE):
    logger.info(f"/queue от {update.effective_user.id}")
    db = get_db()
    try:
        rows = (
            db.query(Queue, User)
            .join(User, User.telegram_id == Queue.telegram_id)
            .order_by(Queue.joined_at)
            .all()
        )

        if not rows:
            await update.message.reply_text(
                "Очередь пуста",
                reply_markup=get_keyboard()
            )
            return

        first_queue, first_user = rows[0]
        first_pending = db.query(PendingAccept).filter(
            PendingAccept.telegram_id == first_queue.telegram_id
        ).first()

        waiting_accept = bool(first_pending and datetime.utcnow() <= first_pending.expires_at)

        if waiting_accept:
            text = f"На терке: {first_user.stage_name} (ожидание принятия)\n\nОчередь:\n"
        else:
            text = f"На терке: {first_user.stage_name}\n\nОчередь:\n"

        for i, (_, u) in enumerate(rows[1:], start=1):
            text += f"{i}. {u.stage_name}\n"

        await update.message.reply_text(
            text,
            reply_markup=get_keyboard()
        )
    except Exception as e:
        logger.error(f"Ошибка при получении очереди: {e}")
        await update.message.reply_text(
            "Ошибка при получении очереди",
            reply_markup=get_keyboard()
        )
    finally:
        db.close()


async def take(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    logger.info(f"/take от {user_id}")

    app = context.application
    db = get_db()

    # ---------------- проверка существлвания пользователя и слздание если его нет ---------------- #


    try:

        user = db.query(User).filter(User.telegram_id == user_id).first()
        if not user:
            db.add(User(telegram_id=user_id, stage_name="Без имени"))
            db.commit()
            #после создания пользователя надо получить его снова
            user = db.query(User).filter(User.telegram_id == user_id).first()

        # ---------------- проверка прошло ли 3 часа с последнего использования терки ---------------- #


        if user.last_terka_used_at:
            time_since_last_use = datetime.utcnow() - user.last_terka_used_at
            if time_since_last_use.total_seconds() < 10800:  #3 часа = 10800 секунд
                remaining_seconds = int(10800 - time_since_last_use.total_seconds())
                await update.message.reply_text(
                    "Вы уже брали терку недавно",
                    reply_markup=get_keyboard()
                )
                return

        # ---------------- проверка нахождения пользователя в очереди сейчас ---------------- #


        existing_queue = db.query(Queue).filter(Queue.telegram_id == user_id).first()
        if existing_queue:
            await update.message.reply_text(
                "Вы уже в очереди",
                reply_markup=get_keyboard()
            )
            return


        existing_pending = db.query(PendingAccept).filter(
            PendingAccept.telegram_id == user_id
        ).first()

        # ---------------- проверка нахождения пользователя в состоянии ожидания подтверждения сейчас ---------------- #


        if existing_pending:
            await update.message.reply_text(
                "Вам уже предложили терку. Используйте кнопку '✅ Принять терку'",
                reply_markup=get_keyboard()
            )
            return

        first = db.query(Queue).order_by(Queue.joined_at).first()
        db.add(Queue(telegram_id=user_id, joined_at=datetime.utcnow()))
        db.commit()

        if not first:
            await update.message.reply_text(
                f"Тёрка сейчас свободна. На терку можно встать только после принятия.\n"
                f"Ожидание принятия: используйте кнопку '✅ Принять терку' (у вас 5 минут), иначе вы выйдете из очереди.",
                reply_markup=get_keyboard()
            )
            asyncio.create_task(offer_next(app))
            logger.info(f"Пользователь {user_id} первый в очереди, ожидаем accept")
        else:
            await update.message.reply_text(
                "Вы встали в очередь",
                reply_markup=get_keyboard()
            )
            logger.info(f"Пользователь {user_id} в очереди")

    except Exception as e:
        db.rollback()
        logger.error(f"Ошибка при взятии терки: {e}")
        await update.message.reply_text(
            "Ошибка при добавлении в очередь",
            reply_markup=get_keyboard()
        )
    finally:
        db.close()


async def accept(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    logger.info(f"/accept от {user_id}")

    app = context.application
    db = get_db()
    try:
        pending = db.query(PendingAccept).filter(
            PendingAccept.telegram_id == user_id
        ).first()
        if not pending:
            await update.message.reply_text(
                "Вам сейчас не предлагали терку",
                reply_markup=get_keyboard()
            )
            return

        # Проверяем, не истек ли таймаут
        if datetime.utcnow() > pending.expires_at:
            db.delete(pending)
            db.commit()
            await update.message.reply_text(
                "Время на принятие истекло",
                reply_markup=get_keyboard()
            )
            logger.info(f"Таймаут принятия истек для пользователя {user_id}")
            return

        # ---------------- удаление из очереди пользователя и перемещение его на терку ---------------- #
        queue_entry = db.query(Queue).filter(
            Queue.telegram_id == user_id
        ).first()


        #пользователь не в очереди, но есть pending - возможно состояние некорректно
        if not queue_entry:
            db.delete(pending)
            db.commit()
            await update.message.reply_text(
                "Ошибка: вы не найдены в очереди",
                reply_markup=get_keyboard()
            )
            logger.warning(f"Пользователь {user_id} не найден в очереди при accept")
            return
        first_in_queue = db.query(Queue).order_by(Queue.joined_at).first()

        # ---------------- проверка что пользователь первый в очереди ---------------- #


        if first_in_queue and first_in_queue.telegram_id != user_id:
            db.delete(pending)
            db.commit()
            await update.message.reply_text(
                "Ошибка: вы не первый в очереди",
                reply_markup=get_keyboard()
            )
            logger.warning(f"Пользователь {user_id} не первый в очереди при accept")
            return

        db.delete(pending)
        
        #обновляем время последнего использования терки
        user = db.query(User).filter(User.telegram_id == user_id).first()


        # ---------------- если имени пользователя нет ну вдруг ---------------- #


        if user:
            user.last_terka_used_at = datetime.utcnow()
        else:
            db.add(User(telegram_id=user_id, stage_name="Без имени", last_terka_used_at=datetime.utcnow()))
        
        db.commit()

        await update.message.reply_text(
            "Вы приняли терку",
            reply_markup=get_keyboard()
        )
        asyncio.create_task(schedule_release(app, user_id))
        logger.info(f"Терка принята пользователем {user_id}")

    except Exception as e:
        db.rollback()
        logger.error(f"Ошибка при принятии терки: {e}")
        await update.message.reply_text(
            "Ошибка при принятии терки",
            reply_markup=get_keyboard()
        )
    finally:
        db.close()


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик нажатий кнопок в клавиатуре"""
    user_id = update.effective_user.id
    text = update.message.text
    
    logger.info(f"Нажата кнопка '{text}' от {user_id}")
    
     # ---------------- если пользователь ожидает ввода имени то обрабатываем это в setname ---------------- #


    if user_id in waiting_for_name:
        await setname(update, context)
        return
    
    # Обработка кнопок
    if text == "📋 Очередь":
        await queue(update, context)
    elif text == "🎯 Встать в очередь":
        await take(update, context)
    elif text == "✅ Принять терку":
        await accept(update, context)
    elif text == "📝 Установить имя":
        await setname(update, context)
    else:
        #если это не команда и не кнопка но пользователь ожидает имя то обрабатываем как имя
        if user_id in waiting_for_name:
            await setname(update, context)
        else:
            #игнор других сообщений или показываем клавиатуру
            await update.message.reply_text(
                "Используйте кнопки или команды для управления ботом.",
                reply_markup=get_keyboard()
            )


async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # ---------------- обработчик ошибок для всех исключений ---------------- #
    logger.exception("Ошибка в обработчике")
    
    if update and update.effective_message:
        try:
            await update.effective_message.reply_text(
                "Произошла ошибка. Попробуйте позже",
                reply_markup=get_keyboard()
            )
        except Exception as e:
            logger.error(f"Ошибка при отправке сообщения об ошибке: {e}")