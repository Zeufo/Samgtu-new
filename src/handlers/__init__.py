from aiogram import Router

from .admin import router as admin_router
from .common import router as common_router
from .fallback import router as fallback_router
from .get_file import router as get_file_router
from .load_file import router as load_file_router
from .registration import router as registration_router
from .schedule import router as schedule_router
from .startup import router as start_up_router


def get_main_router():
    main_router = Router()
    main_router.include_routers(
        load_file_router,
        get_file_router,
        common_router,
        registration_router,
        schedule_router,
        start_up_router,
        admin_router,
        fallback_router,
    )

    return main_router
