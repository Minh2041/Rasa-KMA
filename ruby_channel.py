import asyncio
import logging
import time

from rasa.core.channels.rest import RestInput
from academic_questions import academic_query
from ruby_replies import quick_reply


logger = logging.getLogger(__name__)

PROCESSING_TIMEOUT = 75


class RubyRestInput(RestInput):
    def blueprint(self, on_new_message):
        async def handle(message):
            if str(message.sender_id).startswith("htsv_"):
                query = academic_query(message.text)
                if query:
                    await message.output_channel.send_custom_json(
                        message.sender_id, {"academic": query}
                    )
                    return

            answer = quick_reply(message.text)

            if answer:
                await message.output_channel.send_text_message(
                    message.sender_id,
                    answer
                )
                return

            started = time.monotonic()

            logger.info(
                "Ruby: bắt đầu xử lý qua Rasa NLU/action."
            )

            try:
                await asyncio.wait_for(
                    on_new_message(message),
                    timeout=PROCESSING_TIMEOUT
                )

            except asyncio.TimeoutError:
                logger.warning(
                    "Ruby: pipeline chưa hoàn tất sau %.1fs.",
                    time.monotonic() - started
                )

                await message.output_channel.send_text_message(
                    message.sender_id,
                    "Ruby-bot đang mất nhiều thời gian để tra cứu. "
                    "Bạn vui lòng thử lại sau hoặc đặt câu hỏi "
                    "cụ thể hơn."
                )

            finally:
                logger.info(
                    "Ruby: kết thúc lượt xử lý sau %.1fs.",
                    time.monotonic() - started
                )

        return super().blueprint(handle)