from aiogram.fsm.state import State, StatesGroup


class AdminAuthState(StatesGroup):
    waiting_for_key = State()


class AddClassState(StatesGroup):
    waiting_for_name = State()


class EditScheduleState(StatesGroup):
    waiting_for_lesson_data = State()


class SubstitutionState(StatesGroup):
    waiting_for_custom_date = State()
    waiting_for_sub_data = State()


class ImportState(StatesGroup):
    waiting_for_file = State()
