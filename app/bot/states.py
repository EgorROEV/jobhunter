"""FSM-состояния диалогов бота."""
from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class ProfileEdit(StatesGroup):
    waiting_value = State()


class ResumeFlow(StatesGroup):
    waiting_vacancy_text = State()


class VacancySearch(StatesGroup):
    waiting_query = State()


class PaymentFlow(StatesGroup):
    waiting_confirmation = State()
