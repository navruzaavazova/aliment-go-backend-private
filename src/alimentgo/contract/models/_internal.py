# Сгенерировано tools/gen_models.py из spec/ (D87) — не править руками: make gen

from pydantic import (
    AnyUrl,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    RootModel,
)
from typing import Annotated, Literal
from uuid import UUID
from datetime import date as date_aliased


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str


class RefreshTokenRequest(BaseModel):
    refresh_token: Annotated[
        str,
        Field(
            description="Refresh-токен сессии — непрозрачная строка, клиент её не разбирает."
        ),
    ]


class Email(RootModel[EmailStr]):
    root: Annotated[
        EmailStr,
        Field(
            description="Сервер сравнивает после trim и приведения к нижнему регистру.",
            examples=["m.ivanova@mail.ru"],
            max_length=254,
        ),
    ]


class Password(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="От 8 до 128 символов, хотя бы одна цифра; любые символы, в том числе кириллица. Заглавная — желательна, не обязательна.\n",
            max_length=128,
            min_length=8,
            pattern="\\d",
        ),
    ]


class RegisterRequest(BaseModel):
    email: Annotated[
        EmailStr,
        Field(
            description="Сервер сравнивает после trim и приведения к нижнему регистру.",
            examples=["m.ivanova@mail.ru"],
            max_length=254,
        ),
    ]
    password: Annotated[
        str,
        Field(
            description="От 8 до 128 символов, хотя бы одна цифра; любые символы, в том числе кириллица. Заглавная — желательна, не обязательна.\n",
            max_length=128,
            min_length=8,
            pattern="\\d",
        ),
    ]


class LoginRequest(BaseModel):
    email: Annotated[
        EmailStr,
        Field(
            description="Сервер сравнивает после trim и приведения к нижнему регистру.",
            examples=["m.ivanova@mail.ru"],
            max_length=254,
        ),
    ]
    password: Annotated[
        str,
        Field(
            description="Правила пароля при входе не проверяются — только пара почта/пароль."
        ),
    ]


class VerifyEmailRequest(BaseModel):
    email: Annotated[
        EmailStr,
        Field(
            description="Сервер сравнивает после trim и приведения к нижнему регистру.",
            examples=["m.ivanova@mail.ru"],
            max_length=254,
        ),
    ]
    code: Annotated[str, Field(examples=["491533"], pattern="^\\d{6}$")]


class EmailRequest(BaseModel):
    email: Annotated[
        EmailStr,
        Field(
            description="Сервер сравнивает после trim и приведения к нижнему регистру.",
            examples=["m.ivanova@mail.ru"],
            max_length=254,
        ),
    ]


class EmailSent(BaseModel):
    resend_after_sec: Annotated[
        int,
        Field(
            description="Через сколько секунд можно запросить письмо снова; клиент показывает отсчёт.",
            examples=[60],
            ge=0,
        ),
    ]


class Counts(BaseModel):
    cases_active: Annotated[
        int,
        Field(
            description="Дела в работе, без завершённых — «· N дел» на S11; `0` — часть не показывается.",
            ge=0,
        ),
    ]
    cases_total: Annotated[
        int,
        Field(
            description="Все дела, включая завершённые — «N дел и их планы» на шаге 1 удаления.",
            ge=0,
        ),
    ]
    documents: Annotated[
        int,
        Field(
            description="Сумма `CaseDigest.documents` по всем делам, включая завершённые, — «N документов» на шаге 1 удаления; та же метрика, что в диалоге удаления дела (AG-0031).\n",
            ge=0,
        ),
    ]
    submissions: Annotated[
        int,
        Field(
            description="Сумма `CaseDigest.submissions` по всем делам — «N подач и их сроки» на шаге 1 удаления.",
            ge=0,
        ),
    ]


class Account(BaseModel):
    """
    Аккаунт для S11; только чтение, в `facts` нет, в модель не уходит.
    """

    email: Annotated[
        EmailStr,
        Field(
            description="Сервер сравнивает после trim и приведения к нижнему регистру.",
            examples=["m.ivanova@mail.ru"],
            max_length=254,
        ),
    ]
    created_at: Annotated[
        AwareDatetime, Field(description="Дата регистрации — «Аккаунт с {D}» на S11.")
    ]
    counts: Counts


class DeleteAccountRequest(BaseModel):
    password: Annotated[
        str,
        Field(
            description="Пароль аккаунта; правила пароля не проверяются — только совпадение."
        ),
    ]


class Meta(BaseModel):
    min_app_version: Annotated[
        str,
        Field(
            description="Минимальная версия приложения — справка для текста обновления и ссылки на стор, не порог: обновление решает только `426` по `X-Contract-Version` (D70, D87).\n",
            examples=["1.0.0"],
        ),
    ]
    contract_version: Annotated[
        str,
        Field(
            description="Версия контракта, с которой работает сервер — `contract/VERSION` (D15, D88).",
            examples=["0.1"],
        ),
    ]
    rules_version: Annotated[str, Field(examples=["v1"])]
    catalog_version: Annotated[str, Field(examples=["v1"])]
    question_bank_version: Annotated[str, Field(examples=["v1"])]


class Detail(BaseModel):
    model_config = ConfigDict(
        extra="allow",
    )
    code: str
    message: str


class Error(BaseModel):
    detail: Detail


class TemplateId(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="Внутренний id документа каталога — префикс типа и `snake_case` (D18).",
            examples=["complaint_osp_head"],
            pattern="^(req|pet|complaint|claim|notice)_[a-z0-9_]+$",
        ),
    ]


class QuestionId(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="Id вопроса банка — `q<блок>_<номер>` по нумерации клиента (D18).",
            examples=["q5_1"],
            pattern="^q[0-9]+_[0-9]+$",
        ),
    ]


class LastTurn(BaseModel):
    """
    Последний законченный ход дела (`Case.last_turn`).
    """

    turn_id: UUID
    status: Annotated[
        Literal["need_info", "ready", "stop", "failed", "cancelled"],
        Field(
            description="Итог хода — как `Turn.status`, без `processing`. Незнакомое значение клиент показывает как `unknown`: `stop` по нему не определяется.\n"
        ),
    ]


class Counts1(BaseModel):
    appeals: Annotated[
        int,
        Field(
            description="Подачи с документом-выходом, жалоба не подана — как `appeal_running` (счётчик «N ЖАЛОБ», AG-0030).\n",
            ge=0,
        ),
    ]
    missing_data: Annotated[
        int,
        Field(
            description="Показанные документы текущего плана (как `documents`) с `missing_fields`; `0`, пока идёт ход.\n",
            ge=0,
        ),
    ]
    ready_to_submit: Annotated[
        int,
        Field(
            description="Готовые показанные документы текущего плана (как `documents`) без подачи; `0`, пока идёт ход.\n",
            ge=0,
        ),
    ]
    awaiting_reply: Annotated[
        int, Field(description="Подачи в `waiting`, `check`, `in_transit`.", ge=0)
    ]


class NearestReply(BaseModel):
    submission_id: UUID
    due_at: date_aliased
    deadline_kind: Literal["working_days", "calendar_days"]
    deadline_total: Annotated[int, Field(ge=1)]
    elapsed: Annotated[int, Field(ge=0)]


class CasePatch(BaseModel):
    """
    Тело `updateCase` — merge-patch по полям дела.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    custom_title: Annotated[
        str | None,
        Field(
            description="Своё название; `null` — вернуть название из плана.",
            max_length=60,
            min_length=1,
        ),
    ] = None
    status: Annotated[
        Literal["active", "archived"] | None,
        Field(description="`archived` — завершить, `active` — вернуть в работу."),
    ] = None


class FactsPatch(BaseModel):
    """
    Частичные `Facts` для JSON Merge Patch (RFC 7396): те же поля и типы, все необязательны; `null` хранится, а не стирает значение (D91 п. 4), массивы заменяются целиком. Проверяется результат мержа по `Facts`: незнакомый ключ и чужая `schema_version` — `422` с путём (D91 п. 7).

    """


class BlockId(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="Id спецблока — `QuestionBank.blocks[].id`, латиница `snake_case` (AG-0036, D74). Незнакомый клиенту id (банк в кэше старше плана) — блок не показывается.\n",
            examples=["koap_5_35_1"],
            pattern="^[a-z][a-z0-9_]*$",
        ),
    ]


class FollowUpAnswer2(BaseModel):
    """
    Ответ «да / нет / не знаю» с раскрытием под вариантом `QuestionFollowUp.on_value` (AG-0027, D66). Форма — по виду раскрытия, ровно один ключ кроме `status`: `period` — `year_period` (`YearPeriod`) и `month_period` (`MonthPeriod`); `date` — дата; `text` — свободный текст (AG-0036, D74). Раскрытие не `null` только при `status` = `on_value`; поле необязательное внутри раскрытия — `null` и при нём. Поле `facts` с этим объектом заполнено, когда `status` не `null` (architecture §7.7).

    """

    model_config = ConfigDict(
        extra="forbid",
    )
    status: Literal["yes", "no", "unknown"]
    date: date_aliased | None


class FollowUpAnswer3(BaseModel):
    """
    Ответ «да / нет / не знаю» с раскрытием под вариантом `QuestionFollowUp.on_value` (AG-0027, D66). Форма — по виду раскрытия, ровно один ключ кроме `status`: `period` — `year_period` (`YearPeriod`) и `month_period` (`MonthPeriod`); `date` — дата; `text` — свободный текст (AG-0036, D74). Раскрытие не `null` только при `status` = `on_value`; поле необязательное внутри раскрытия — `null` и при нём. Поле `facts` с этим объектом заполнено, когда `status` не `null` (architecture §7.7).

    """

    model_config = ConfigDict(
        extra="forbid",
    )
    status: Literal["yes", "no", "unknown"]
    text: Annotated[
        str | None,
        Field(
            description="Свободный текст — может содержать ПДн (D93).", max_length=300
        ),
    ]


class MultiFollowUpAnswer(BaseModel):
    """
    Ответ `multi` с раскрытием `text` под вариантом `on_value` — «Другое (свободный текст)» (AG-0036, D74). `values` — как обычный ответ `multi`; `text` не `null` только при `on_value` в `values`. **ПДн:** `text` — свободный текст (D93): в `situation.clarifications` и в модель не уходит, только в поле `facts` вопроса.

    """

    model_config = ConfigDict(
        extra="forbid",
    )
    values: list[str]
    text: Annotated[str | None, Field(max_length=300)]


class Period(BaseModel):
    """
    Период «с — по». Форму предложил фронт: в architecture §7.2 тип `period` не задан.

    """

    model_config = ConfigDict(
        extra="forbid",
    )
    from_: Annotated[date_aliased, Field(alias="from")]
    to: Annotated[
        date_aliased | None, Field(description="`null` — по настоящее время")
    ] = None


class MonthPeriod(BaseModel):
    """
    Период «месяц и год» — раскрытие `month_period`: неустойка считается помесячно (AG-0036, D74). Ключи — не `from`/`to` и не `from_year`/`to_year`: иначе `oneOf` совпал бы с `Period` или `YearPeriod` (урок D66). «По сегодня» — `to_month: null`.

    """

    model_config = ConfigDict(
        extra="forbid",
    )
    from_month: Annotated[
        str,
        Field(
            description="`ГГГГ-ММ`, не позже текущего месяца.",
            examples=["2023-03"],
            pattern="^[0-9]{4}-(0[1-9]|1[0-2])$",
        ),
    ]
    to_month: Annotated[
        str | None,
        Field(
            description="Не раньше `from_month`, не позже текущего месяца; `null` — по сегодня.",
            pattern="^[0-9]{4}-(0[1-9]|1[0-2])$",
        ),
    ]


class YearPeriod(BaseModel):
    """
    Период годами «2022–2024» — раскрытие вопросов о больничных и вычетах (ответ клиента 7 от 11.10.2026; AG-0027, D66). Один год — `from_year` = `to_year`; «по сегодня» — `to_year: null` (ответ клиента 3.5 от 14.10.2026; AG-0028, D67).

    """

    model_config = ConfigDict(
        extra="forbid",
    )
    from_year: Annotated[int, Field(description="Не позже текущего года.", ge=1900)]
    to_year: Annotated[
        int | None,
        Field(
            description="Не меньше `from_year`, не позже текущего года; `null` — по сегодня.",
            ge=1900,
        ),
    ]


class TurnAccepted(BaseModel):
    turn_id: UUID
    status: Literal["processing"]


class Input(BaseModel):
    """
    Ввод хода как в `TurnRequest`, но `message` после итога разбора (`ready`, `stop`) или TTL — `null`: текст стёрт (AG-0033, D72). Пока текст жив — для раундов S7, повтора с фидбеком валидатора и «Повторить» на S6.

    """

    model_config = ConfigDict(
        extra="forbid",
    )
    message: None


class TurnFailure(BaseModel):
    """
    Почему ход упал. Разные причины — разные тексты на S6 (CLAUDE.md, «Ошибки»); повтор — новый ход с тем же вводом.

    """

    code: Annotated[
        Literal["validation_failed", "model_unavailable", "timeout", "internal_error"],
        Field(
            description="`validation_failed` — ответ модели не прошёл валидацию и после повтора с фидбеком (D9); `model_unavailable` — модель не ответила или вернула ошибку; `timeout` — ход не уложился в лимит бэкенда (AG-0033; 120 с, D90); `internal_error` — всё остальное. Незнакомое значение клиент показывает как `unknown`.\n"
        ),
    ]


class PlanVersion(BaseModel):
    """
    Только при `kind: plan_version`.
    """

    version: Annotated[int, Field(ge=1)]
    turn_id: Annotated[
        UUID, Field(description="Ход, давший версию, — открыть текущую S8 (`ТЕКУЩАЯ`).")
    ]
    steps_count: Annotated[int, Field(ge=0)]
    documents_count: Annotated[int, Field(ge=0)]
    is_current: bool


class Submission(BaseModel):
    """
    Только при `kind: submission` — подачи одного дня и одного канала одним событием, выводится при чтении из `facts.submissions` (D90). Нажатие — «Мои подачи».

    """

    count: Annotated[int, Field(ge=1)]
    channel: Literal["in_person", "post"]


class Gist(RootModel[str | None]):
    root: Annotated[
        str | None,
        Field(
            description="Суть хода без имён, ≤ 80 символов — строка ленты и S10 (AG-0033, D72). Свободный текст модели (запрет 3): в .docx не попадает. Проверку на ПДн делает бэкенд; не прошла — `null`, повторно модель не зовём. По правилу имён нет, но гарантии нет (проверка — D93) — в модель и prod-логи не уходит.\n",
            max_length=80,
        ),
    ]


class NeedInfoResult(BaseModel):
    status: Literal["need_info"]
    gist: Annotated[
        str | None,
        Field(
            description="Суть хода без имён, ≤ 80 символов — строка ленты и S10 (AG-0033, D72). Свободный текст модели (запрет 3): в .docx не попадает. Проверку на ПДн делает бэкенд; не прошла — `null`, повторно модель не зовём. По правилу имён нет, но гарантии нет (проверка — D93) — в модель и prod-логи не уходит.\n",
            max_length=80,
        ),
    ]
    round: Annotated[int, Field(ge=1, le=3)]
    questions: Annotated[
        list[QuestionId],
        Field(
            description="Id вопросов банка; текст и варианты — `/question-bank`. Без `block_id` — не больше четырёх (D8), с `block_id` — только вопросы этого блока, не больше шести (AG-0036).\n",
            max_length=6,
            min_length=1,
        ),
    ]
    reason: str
    block_id: Annotated[
        BlockId | None,
        Field(
            description="Вопросы спецблока — S7 в шапке пишет «{Блок} · вопросы» вместо «Уточнение N из 3»; ответ на них — ход с `block_id` (AG-0036, D74). Нет ключа или `null` — обычный раунд. Модель ставит его сама, когда включает блок по правилам, или повторяет `block_id` хода блока; из банка — проверяет валидатор (architecture §7.7).\n"
        ),
    ] = None


class StopResult(BaseModel):
    status: Literal["stop"]
    gist: Annotated[
        str | None,
        Field(
            description="Суть хода без имён, ≤ 80 символов — строка ленты и S10 (AG-0033, D72). Свободный текст модели (запрет 3): в .docx не попадает. Проверку на ПДн делает бэкенд; не прошла — `null`, повторно модель не зовём. По правилу имён нет, но гарантии нет (проверка — D93) — в модель и prod-логи не уходит.\n",
            max_length=80,
        ),
    ]
    reason_code: Literal["abroad", "out_of_scope", "appeal_cassation"]
    message: str


class MissingField(BaseModel):
    """
    Поле дозаполнения на S9 (AG-0021). Подписи и подсказки — данные шаблона, не ARB.
    """

    field: Annotated[
        str,
        Field(
            description="Путь в `facts` (точечная нотация).",
            examples=["debtor_profile.employer_name"],
        ),
    ]
    label: Annotated[str, Field(examples=["Место работы должника"])]
    hint: str | None
    required: bool
    kind: Annotated[
        Literal["text", "multiline", "date", "number"],
        Field(
            description="Тип ввода. `multiline` — многострочный текст («Новые обстоятельства о должнике», AG-0026). Неизвестное значение клиент читает как `unknown` и показывает текстовым полем.\n"
        ),
    ]
    max_length: Annotated[
        int | None,
        Field(
            description="Предел длины текста у `text` и `multiline`; `null` — без предела. Клиент режет ввод и показывает счётчик у `multiline` (AG-0026).\n"
        ),
    ] = None
    notice: Annotated[
        Literal["ufssp_instruction", "document_only"] | None,
        Field(
            description="Плашка над группой поля на S9 (AG-0026): `ufssp_instruction` — инструкция клиента, где взять адрес и руководителя ГУФССП, с «Открыть сайт»; `document_only` — «Попадёт только в этот документ» у полей, которые не пишутся в `facts` (`transient`). Плашку ставит первое поле группы с `notice`; незнакомое значение — без плашки.\n"
        ),
    ] = None
    group: Annotated[
        str | None,
        Field(
            description="Заголовок группы полей на экране (например «Паспорт взыскателя»); `null` — без группы."
        ),
    ]
    affects_paragraph: Annotated[
        str | None,
        Field(
            description="Только у необязательного поля: какой абзац выпадет, если оставить пустым («об аресте зарплаты»). `null` — абзаца нет.\n"
        ),
    ]
    transient: Annotated[
        bool,
        Field(
            description="`true` — реквизиты взыскателя (`x-pii`): не пишутся в `facts`, уходят только в `transient_facts` рендера (⏳ Q9).\n"
        ),
    ]


class FileLink(BaseModel):
    url: AnyUrl
    expires_at: AwareDatetime
    file_name: Annotated[
        str,
        Field(
            description="Имя файла для системного «Сохранить» (AG-0017); без персональных данных.",
            examples=["Жалоба начальнику ОСП.docx"],
        ),
    ]


class CatalogGroup(BaseModel):
    code: Annotated[
        str,
        Field(
            description="Код группы — формат, латиница `snake_case`.",
            examples=["base_petitions"],
        ),
    ]
    title: Annotated[
        str,
        Field(
            description="Название раздела каталога клиента, как у клиента.",
            examples=["Базовый алгоритм — ходатайства"],
        ),
    ]
    template_ids: Annotated[
        list[TemplateId],
        Field(
            description="Документы группы в порядке клиента; каждый id есть в `items`. Один id может входить в несколько групп (дубли каталога).\n"
        ),
    ]


class Addressee(
    RootModel[Literal["osp", "ufssp", "fssp", "prosecutor", "court", "fns", "other"]]
):
    root: Literal["osp", "ufssp", "fssp", "prosecutor", "court", "fns", "other"]


class ClosedReason(BaseModel):
    code: Annotated[str, Field(examples=["no_grounds"], pattern="^[a-z][a-z0-9_]*$")]
    text: str


class Checklist(BaseModel):
    id: Annotated[str, Field(examples=["deal_evidence"], pattern="^[a-z][a-z0-9_]*$")]
    items: Annotated[list[str], Field(min_length=1)]


class Step(BaseModel):
    text: str
    quote: Annotated[
        str | None,
        Field(
            description="Текст для копирования под шагом — без кавычек-ёлочек. Плейсхолдеры `{{путь.в.facts|по умолчанию}}` подставляет приложение из дела на устройстве; значения нет — «(по умолчанию)», как у клиента. ПДн в модель не уходят: модель видит только id инструкции.\n",
            examples=[
                "Прошу сообщить, принято ли на реализацию имущество должника ({{debtor.full_name|ФИО}}), переданное приставом ({{enforcement.osp.name|ОСП}})."
            ],
        ),
    ] = None


class BlockNote(BaseModel):
    """
    Фиксированная плашка шага по `PlanStep.warnings[].code` (AG-0047, D82).
    """

    code: Annotated[str, Field(examples=["calc_complex"], pattern="^[a-z][a-z0-9_]*$")]
    tone: Annotated[
        Literal["lawyer", "neutral"],
        Field(
            description="`lawyer` — жёлтая плашка юриста с кнопкой «Обратиться к юристу»; `neutral` — справка. Незнакомый тон клиент показывает как `neutral`.\n"
        ),
    ]
    title: Annotated[
        str | None,
        Field(
            description="Заголовок плашки; у `lawyer` без заголовка — «Нужна помощь юриста» приложения.",
            examples=["Математика сложная?"],
        ),
    ] = None
    text: str


class QuestionField(BaseModel):
    key: Annotated[
        str,
        Field(
            description="Ключ в объекте ответа и в поле `facts` вопроса. Не `status`, `period`, `from`, `to` — ключи других форм `AnswerValue` (D66).\n",
            examples=["name"],
        ),
    ]
    label: Annotated[str, Field(examples=["Название"])]
    required: bool


class QuestionFollowUp(BaseModel):
    on_value: Annotated[str, Field(examples=["yes"])]
    type: Annotated[
        Literal["year_period", "date", "text", "month_period"],
        Field(
            description="`year_period` — годы (AG-0027); `date` — одна дата («Да (укажите дату)»), `text` — свободный текст до `max_length` («Другое»), `month_period` — месяц и год (`MonthPeriod`) — AG-0036, D74.\n"
        ),
    ]
    label: Annotated[
        str | None,
        Field(
            description="Подпись поля раскрытия — «Дата постановления», «Период» (наш текст, ⏳ Q72). `null` — подпись по умолчанию из приложения.\n"
        ),
    ] = None
    max_length: Annotated[
        int | None, Field(description="Только у `text`; `null` — 300.", ge=1)
    ] = None


class QuestionOption(BaseModel):
    value: str
    label: str
    exclusive: Annotated[
        bool | None,
        Field(
            description="Вариант `multi`, который снимает остальные и снимается любым из них — «Ничего из этого» (AG-0027). В ответ не попадает: отмечен он — `[]`.\n"
        ),
    ] = False


class QuestionShowIf(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    question_id: Annotated[
        str,
        Field(
            description="Id вопроса банка — `q<блок>_<номер>` по нумерации клиента (D18).",
            examples=["q5_1"],
            pattern="^q[0-9]+_[0-9]+$",
        ),
    ]
    values: Annotated[
        list[str],
        Field(
            description="`value` вариантов вопроса `question_id`; подходит любой.",
            min_length=1,
        ),
    ]


class StepLink(
    RootModel[
        Literal[
            "fssp_osp_search",
            "fssp_ip_database",
            "rosim_regional",
            "torgi_gov_lots",
            "alimony_indexation_calc",
            "rosstat_salaries",
            "penalty_calc",
            "fssp_wanted_search",
            "admin_claim_guide",
        ]
    ]
):
    root: Annotated[
        Literal[
            "fssp_osp_search",
            "fssp_ip_database",
            "rosim_regional",
            "torgi_gov_lots",
            "alimony_indexation_calc",
            "rosstat_salaries",
            "penalty_calc",
            "fssp_wanted_search",
            "admin_claim_guide",
        ],
        Field(
            description="Сайт инструкции шага (AG-0036, D74). Адреса — у приложения (`PlanLinks`), список — из правил клиента (`rules/v2/special_blocks.md`): `fssp_osp_search` — поиск ОСП на сайте ФССП; `fssp_ip_database` — банк данных исполнительных производств; `rosim_regional` — сайты ТУ Росимущества; `torgi_gov_lots` — реестр лотов torgi.gov.ru; `alimony_indexation_calc` — калькулятор индексации твёрдой суммы; `rosstat_salaries` — таблица Росстата по СЗП; `penalty_calc` — калькулятор неустойки; `fssp_wanted_search` — реестр розыска ФССП (AG-0047, D82); `admin_claim_guide` — PDF клиента «инструкция по иску» (правило 4 «Административного иска», К-6): не сайт, а строка `GuideFileRow` в шаге, файл — `GET /api/v1/guides/admin_claim` (AG-0047, D83). Незнакомый id клиент пропускает.\n"
        ),
    ]


class PlanDocument(BaseModel):
    template_id: Annotated[
        str,
        Field(
            description="Внутренний id документа каталога — префикс типа и `snake_case` (D18).",
            examples=["complaint_osp_head"],
            pattern="^(req|pet|complaint|claim|notice)_[a-z0-9_]+$",
        ),
    ]
    required: bool
    condition: str | None


class PlanWarning(BaseModel):
    code: Annotated[
        str,
        Field(
            description="Из перечня кодов (architecture §7.7 п. 2). У предупреждений шага (`steps[].warnings`) — `lawyer_required` (плашка «Нужна помощь юриста» у искового шага) и `state_fee` (госпошлина), AG-0036, D74. Код строкой: незнакомый клиент показывает нейтрально по `text`. Код из `QuestionBank.blocks[].notes` (AG-0047, D82: `calc_complex`, `admin_claim_state_fee`, `admin_claim_lawyer`, `pretrial_not_passed`) — фиксированная плашка: заголовок, текст и тон — из банка, `text` модели не показывается и может быть пустым. У предупреждений блока (`blocks[].warnings`) — только коды из `notes` блока (AG-0047, D83).\n",
            examples=[
                "no_gosuslugi",
                "lawyer_recommended",
                "lawyer_required",
                "state_fee",
                "calc_complex",
            ],
        ),
    ]
    text: Annotated[
        str,
        Field(
            description="Свободный текст модели (D6). У кода из `notes` банка — пустая строка: текст плашки — клиента из банка (AG-0047, D82).\n"
        ),
    ]


class Deadline(BaseModel):
    """
    Срок — правило клиента 🔒; дни считает код, а не модель (D13).
    """

    kind: Annotated[
        Literal["working_days", "calendar_days", "months"],
        Field(
            description="`calendar_days` — «10 суток» из architecture §6; `months` — «1 месяц» (ст. 85 ФЗ-229, «Арест»): то же число через `value` месяцев, такого числа нет — последний день месяца, день нерабочий — следующий рабочий (ст. 16 ФЗ-229, ⏳ Q103; AG-0054, D89)."
        ),
    ]
    value: Annotated[int, Field(ge=1)]
    from_: Annotated[
        Literal[
            "delivery",
            "refusal",
            "writ_received",
            "last_reply",
            "arrest_imposed",
            "appraisal_done",
            "ruling_received",
        ],
        Field(
            alias="from",
            description="`delivery` — штамп ОСП или вручение почтой; `refusal` — получение отказа: от `response_at` подачи, то есть от даты получения ответа (копии) взыскателем, а не от даты документа (architecture §6; «10 суток со дня вручения копии» по 5.35.1 КоАП — AG-0054, D89); `writ_received` — получение листа ОСП, отсчёт от `facts.enforcement.writ_received_at` при `writ_sent: true` (лист не направлен — срока нет), `submission_template_id` не используется (срок возбуждения, AG-0034, D73); `last_reply` — получение последнего ответа пристава, отсчёт от `facts.blocks.admin_claim.last_reply.date` при `status: yes` (q22_3, К-12; срок административного иска, AG-0047, D83), `submission_template_id` не используется; `status: no` («бездействие») или даты нет — срока нет, на экране относительный. `arrest_imposed`, `appraisal_done` — наложение ареста и оценка по опроснику «Ареста»: `facts.blocks.arrest_sale.arrest_imposed.date` и `.appraisal_done.date` (q12_7, q12_8; сроки жалоб по ст. 85 и ч. 6 ст. 87 ФЗ-229); `ruling_received` — получение нового определения по КоАП: `facts.blocks.koap_5_35_1.ruling_received.date` (q15_3, «Получил определение» в конце Пути Б) — AG-0054, D89. У них отсчёт — только при `status: yes`, `submission_template_id` не используется; иначе срока нет, на экране относительный. Незнакомое значение клиент читает как `unknown` и показывает срок относительным (D15).\n",
        ),
    ]
    submission_template_id: Annotated[
        TemplateId | None,
        Field(
            description="Подача, от которой идёт отсчёт (`facts.submissions[].template_id`, из каталога — проверяет валидатор). По её `delivered_at` (или `response_at` при `from: refusal`) клиент считает дату (architecture §6). `null` — подачи ещё нет, срок на экране относительный. Поле необязательное: нет ключа — то же, что `null`. Дат модель не видит (D13). Добавлено в AG-0015 (D54).\n"
        ),
    ] = None


class StepAlternative(BaseModel):
    """
    Вариант «или» внутри шага — свободный текст модели той же категории, что `steps[].title` / `body` (D6, D74).
    """

    title: str
    body: Annotated[str, Field(max_length=600)]
    documents: list[TemplateId]


class StepCondition(BaseModel):
    text: str
    depends_on_step: Annotated[
        int | None,
        Field(
            description="`n` шага, ответ на документ которого запускает эту ветку. По первому документу того шага S8 показывает «Пришёл ответ»: подача есть — её правка (S4.5b), нет — S9 документа для отметки. Шага нет или у него нет документа из каталога — кнопки нет (AG-0034, D73).\n"
        ),
    ] = None


class Bank(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    name: str | None = None
    account: str | None = None
    bik: str | None = None


class Creditor(BaseModel):
    """
    Взыскатель — шапка любого документа. Паспорт, СНИЛС, ИНН и банковские реквизиты нужны только `req_open_enforcement`; хранить ли их — ⏳ Q9.

    """

    model_config = ConfigDict(
        extra="forbid",
    )
    full_name: str | None = None
    address: str | None = None
    phone: str | None = None
    email: str | None = None
    passport: str | None = None
    snils: str | None = None
    inn: str | None = None
    bank: Bank | None = None


class Employer(BaseModel):
    """
    В модель уходит только `employer_known` — известен ли работодатель.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    name: str | None = None
    address: str | None = None


class KnownAddress(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    kind: Literal["mother", "partner", "rental", "other"]
    address: str


class Debtor(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    full_name: str | None = None
    birth_date: date_aliased | None = None
    address_registration: str | None = None
    address_actual: str | None = None
    employer: Annotated[
        Employer | None,
        Field(
            description="В модель уходит только `employer_known` — известен ли работодатель."
        ),
    ] = None
    inn: str | None = None
    snils: str | None = None
    contacts: str | None = None
    known_addresses: Annotated[
        list[KnownAddress] | None,
        Field(
            description="В модель уходит только количество — `known_addresses_count`."
        ),
    ] = None


class Child(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    full_name: str
    birth_date: date_aliased


class Writ(BaseModel):
    """
    Исполнительный документ.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    type: Literal["court_decision", "court_order"] | None = None
    issued_by: Annotated[
        str | None, Field(description="Название суда — только в шапку документа.")
    ] = None
    issued_at: date_aliased | None = None
    number: str | None = None


class Alimony(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    kind: Literal["share", "fixed", "mixed"] | None = None
    share: Annotated[
        str | None,
        Field(
            description="Назначенная доля от дохода строкой. Не enum: суд назначает любую долю — дети от разных браков, несколько взыскателей. Экран S4.3 даёт чипы 1/6 · 1/4 · 1/3 · 1/2 как быстрый выбор (AG-0009).\n",
            examples=["1/4"],
        ),
    ] = None
    fixed_amount: float | None = None
    fixed_since: Annotated[
        date_aliased | None,
        Field(
            description="Дата начала взыскания твёрдой суммы — её спрашивает S4.3 (AG-0009).\n"
        ),
    ] = None
    mixed_variant: Annotated[
        Literal["a", "b"] | None,
        Field(description="`a` — доли, но не ниже ПМ; `b` — доли + ТДС."),
    ] = None


class Osp(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    name: str | None = None
    address: str | None = None


class Ufssp(BaseModel):
    """
    ГУФССП региона — адресат жалобы 2-го уровня и заявления о служебной проверке (ответ клиента 3). Название и адрес вводит взыскатель на S9 полями `missing_fields` с плашкой `ufssp_instruction`; бэкенд название по `region` не подставляет (ответ клиента 3.2 от 14.10.2026; пересмотр D65 в D67).

    """

    model_config = ConfigDict(
        extra="forbid",
    )
    name: str | None = None
    address: str | None = None


class Payments(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    pays: Literal["direct", "via_bailiff", "no", "irregular", "unknown"] | None = None
    details: Annotated[
        str | None, Field(description="Свободный текст — может содержать ПДн (D93).")
    ] = None


class Refusal(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    about: Annotated[
        str,
        Field(
            description="Внутренний id документа каталога — префикс типа и `snake_case` (D18).",
            examples=["complaint_osp_head"],
            pattern="^(req|pet|complaint|claim|notice)_[a-z0-9_]+$",
        ),
    ]
    kind: Literal["unmotivated", "motivated"]
    date: date_aliased | None = None


class BailiffWork(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    last_actions: Annotated[
        str | None, Field(description="Свободный текст — может содержать ПДн (D93).")
    ] = None
    problems: (
        list[
            Literal[
                "inaction", "formal_replies", "unlawful_orders", "no_response", "other"
            ]
        ]
        | None
    ) = None
    documents_on_hand: (
        list[
            Literal[
                "opening_order",
                "debt_calc",
                "refusals",
                "complaints_and_replies",
                "other",
            ]
        ]
        | None
    ) = None
    refusals: list[Refusal] | None = None
    unfulfilled: list[TemplateId] | None = None


class Submission1(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    id: Annotated[
        UUID | None,
        Field(
            description="Id подачи — ставит сервер (`addSubmission`, `patchCaseFacts` для элементов без `id`); в запросах необязателен, в теле `addSubmission` и `updateSubmission` игнорируется. Нужен для правки и удаления подачи и связи с `SubmissionTrack`. В модель не уходит (AG-0023, D63).\n"
        ),
    ] = None
    template_id: Annotated[
        str,
        Field(
            description="Внутренний id документа каталога — префикс типа и `snake_case` (D18).",
            examples=["complaint_osp_head"],
            pattern="^(req|pet|complaint|claim|notice)_[a-z0-9_]+$",
        ),
    ]
    submitted_at: date_aliased
    delivered_at: Annotated[
        date_aliased | None,
        Field(
            description="Штамп ОСП или вручение почтой — от этой даты отсчёт сроков. Лично — равна `submitted_at`; почтой — `null`, пока письмо не вручено: подача «в пути», срок не идёт (пересмотр D62, D63).\n"
        ),
    ] = None
    channel: Literal["in_person", "post"]
    response: Annotated[
        Literal["none", "refusal", "formal_reply", "certificate", "notice", "fulfilled"]
        | None,
        Field(
            description="Ответ пристава: нет ответа · отказ · отписка · справка · уведомление · выполнено. Справка и уведомление ведут трек как отписка — `closed`, выход `complaint_osp_head` (ответ клиента 3.7 от 14.10.2026; D67). `reply` удалён.\n"
        ),
    ] = "none"
    response_at: Annotated[
        date_aliased | None,
        Field(
            description="Дата получения ответа (копии) взыскателем — не дата документа: от неё идёт срок `Deadline.from: refusal` («10 суток со дня вручения копии» по 5.35.1 КоАП, ответы клиента 27.11, AG-0054, D89)."
        ),
    ] = None
    refusal_kind: Annotated[
        Literal["unmotivated", "motivated"] | None,
        Field(
            description="Вид отказа у документов по 5.35.1 КоАП и 157 УК (`CatalogItem.category` `koap_5_35_1`, `uk_157`), К-26 от 16.11 (AG-0043, D75): `motivated` — определение об отказе в возбуждении дела по КоАП — жалоба в районный суд, 10 суток; `unmotivated` — постановление об отказе в удовлетворении ходатайства в рамках ФЗ-229 — «или» жалоба в районный суд по КоАП, «или» административный иск по КАС. Только при `response = refusal`, иначе `null` (D59).\n"
        ),
    ] = None
    tracking_number: Annotated[
        str | None,
        Field(
            description="Почтовый идентификатор отправления — при `channel = post` обязателен, 14 цифр; при `in_person` — `null`. Подставляется в жалобу, в модель не уходит (AG-0026, D65; обязателен — ответ клиента 3.8 от 14.10.2026, D67).\n",
            pattern="^\\d{14}$",
        ),
    ] = None
    response_doc_kind: Annotated[
        Literal["ruling", "other"] | None,
        Field(
            description="Вид документа ответа пристава: постановление · иной ответ. Только при `response` `formal_reply` или `refusal`, иначе `null`; уходит в модель (AG-0026, D65, ответ клиента 10). Справка и уведомление — значения `response` (D67).\n"
        ),
    ] = None
    response_number: Annotated[
        str | None,
        Field(
            description="Номер документа ответа — при `response` `formal_reply`, `refusal`, `notice`, `fulfilled`, иначе `null`: у справки номера нет (ответ клиента 3.7, D67). В жалобу «Постановление № … от … — отказ в …». В модель не уходит (AG-0026, D65).\n",
            max_length=50,
        ),
    ] = None
    response_essence: Annotated[
        Literal[
            "refuse_debt_calc",
            "refuse_account_arrest",
            "refuse_special_right_limit",
            "refuse_accounting_check",
            "refuse_address_visit",
            "refuse_search",
            "refuse_admin_liability",
            "other",
        ]
        | None,
        Field(
            description="Суть ответа из списка клиента (ответ 10): отказ в расчёте задолженности · в аресте счетов · в ограничении спец. права · в проверке бухгалтерии · в выходе по адресу · в розыске · в привлечении к административной ответственности · иное. Только при `response` `formal_reply` или `refusal`, иначе `null`; уходит в модель (AG-0026, D65).\n"
        ),
    ] = None
    response_essence_text: Annotated[
        str | None,
        Field(
            description="Суть ответа своими словами — при `response_essence = other`, а также при `response` `certificate` и `notice` (списка сути у них нет, D67), иначе `null`; пустой текст допустим. В модель не уходит (AG-0026, D65, Q22).\n",
            max_length=300,
        ),
    ] = None


class BailiffReaction(
    RootModel[Literal["nothing", "refused", "arrested_no_claim", "claim_filed"] | None]
):
    root: Annotated[
        Literal["nothing", "refused", "arrested_no_claim", "claim_filed"] | None,
        Field(
            description="«Что сделал пристав?» по заявлению взыскателя — вопросы блоков «Выдел доли», «Оспаривание сделки», «Земельный участок» (AG-0036, D74). `arrested_no_claim` — только «Выдел доли».\n"
        ),
    ]


class YesNoUnknown(RootModel[Literal["yes", "no", "unknown"] | None]):
    root: Literal["yes", "no", "unknown"] | None


class SubmissionTrack(BaseModel):
    """
    Состояние подачи для «Мои подачи». Какой срок у какого документа и какой документ-выход — правила клиента 🔒; таблица дизайнера (AG-0023 SPEC §4) ждёт подтверждения клиента. Незнакомый `state` клиент показывает как `unknown`.

    """

    submission_id: UUID
    state: Annotated[
        Literal[
            "waiting",
            "check",
            "overdue",
            "in_transit",
            "appeal",
            "closed",
            "fulfilled",
            "sent",
        ],
        Field(
            description="`waiting` — ждём ответа, срок идёт; у прокуратуры, Минюста, Росимущества и уполномоченного срока нет — `waiting` без `due_at`, `deadline_kind: none`, на клиенте «Срок ответа — {response_term}» из каталога (ответ 1 от 27.11, D89); `check` — проверка по 157 УК; `overdue` — срок вышел, ответа нет; `in_transit` — почтой, вручения нет; `appeal` — отказ или определение, идёт срок жалобы; `closed` — отписка, справка, уведомление, отказ без срока или истёкший срок жалобы; у отписки, справки и уведомления выход — `complaint_osp_head` (D67); `fulfilled` — выполнено; `sent` — второстепенный адресат, сроки не отслеживаем. `reply` удалён (D67).\n"
        ),
    ]
    deadline_kind: Literal["working_days", "calendar_days", "none"]
    deadline_from: Annotated[
        Literal["delivery", "refusal", "decision"] | None,
        Field(
            description="От чего отсчёт — `delivered_at` или `response_at` (отказ, определение)."
        ),
    ]
    deadline_total: Annotated[int | None, Field(ge=1)]
    elapsed: Annotated[
        int | None,
        Field(
            description="Прошло дней того же вида, что `deadline_kind`, на дату запроса.",
            ge=0,
        ),
    ]
    due_at: date_aliased | None
    exit_template_id: Annotated[
        TemplateId | None,
        Field(
            description="Документ-выход (`overdue`, `appeal`, `closed`), иначе `null`."
        ),
    ]
    exit_in_plan: Annotated[
        bool,
        Field(
            description="`exit_template_id` есть среди документов текущего плана: «Открыть» ведёт на S9 со шагом плана, иначе — на S9 шаблона из каталога (SPEC §3.2).\n"
        ),
    ]


class NextAction(BaseModel):
    """
    Повод действовать по делу (SPEC AG-0029 §3). В одном деле несколько поводов — сервер отдаёт старший по `kind`; несколько подач с вышедшим сроком — с самым ранним `due_at`. Незнакомый `kind` клиент пропускает: карточки «Сейчас» по делу нет. Неприменимые к `kind` поля — `null`.

    """

    kind: Annotated[
        Literal[
            "response_overdue",
            "appeal_running",
            "stop",
            "missing_data",
            "ready_to_submit",
            "plan_stale",
        ],
        Field(
            description="По убыванию срочности: `response_overdue` — срок ответа по подаче вышел (`SubmissionTrack.state: overdue`); `appeal_running` — у подачи есть документ-выход, жалоба не подана: отказ или определение со сроком жалобы (`appeal`), а также `closed` с выходом — отписка, справка, уведомление, отказ без срока или с истёкшим сроком (AG-0030); повод снимается, когда в деле есть подача с `template_id = exit_template_id` после `response_at`; `stop` — последний ход закончился `stop`; `missing_data` — документам плана не хватает данных (`Plan.missing_fields`); `ready_to_submit` — готовые документы плана не поданы; `plan_stale` — план устарел. Документы — показанные, как в `CaseDigest.documents` (D83, D89). Порядок ждёт подтверждения клиента (AG-0029, К-2).\n"
        ),
    ]
    turn_id: Annotated[
        UUID | None,
        Field(
            description="`stop` — ход со `stop`; остальные — ход текущего плана: по нему клиент открывает S8. `null` — плана нет.\n"
        ),
    ]
    submission_id: Annotated[
        UUID | None,
        Field(description="Подача — для `response_overdue` и `appeal_running`."),
    ]
    exit_reason: Annotated[
        Literal["refusal", "ruling", "formal_reply", "certificate", "notice"] | None,
        Field(
            description="Что пришло в ответ — для `appeal_running` (AG-0030): из `submissions[].response` и `refusal_kind` — отказ, мотивированное определение (`refusal_kind: motivated`), отписка, справка, уведомление. По нему карточка дела и «Сейчас» выбирают пилюлю и текст. Незнакомое значение клиент показывает как отказ.\n"
        ),
    ]
    response_at: Annotated[
        date_aliased | None,
        Field(
            description="Дата ответа пристава — для `appeal_running`: сортировка дел без срока жалобы на S2 (AG-0030 SPEC §3).\n"
        ),
    ]
    template_id: Annotated[
        TemplateId | None,
        Field(
            description="Документ-выход (жалоба) — для `response_overdue` и `appeal_running`, как `SubmissionTrack.exit_template_id`.\n"
        ),
    ]
    in_plan: Annotated[
        bool | None,
        Field(
            description="`template_id` есть среди документов текущего плана: S9 со шагом плана, иначе — S9 шаблона из каталога (как `SubmissionTrack.exit_in_plan`).\n"
        ),
    ]
    due_at: Annotated[
        date_aliased | None,
        Field(
            description="`response_overdue` — когда вышел срок ответа; `appeal_running` — последний день срока жалобы; `null` — у ответа срока жалобы нет (отписка, справка, уведомление, отказ без срока); дата раньше дня запроса — срок жалобы истёк (AG-0030).\n"
        ),
    ]
    deadline_kind: Annotated[
        Literal["working_days", "calendar_days"] | None,
        Field(
            description="Вид срока жалобы — для `appeal_running` с идущим сроком: прогресс полной карточки «N из 10 рабочих дней» / «N из 10 суток» (AG-0030); иначе `null`.\n"
        ),
    ]
    deadline_total: Annotated[
        int | None, Field(description="Длина срока жалобы — как `deadline_kind`.", ge=1)
    ]
    elapsed: Annotated[
        int | None,
        Field(
            description="Прошло дней срока жалобы на дату запроса — как `deadline_kind`.",
            ge=0,
        ),
    ]
    documents: Annotated[
        int | None,
        Field(
            description="`missing_data` — сколько документов плана ждут данных; `ready_to_submit` — сколько готовых не подано.\n",
            ge=1,
        ),
    ]


class CaseDigest(BaseModel):
    """
    Сводка дела для карточки на S2 (AG-0030): подпись, пилюли-счётчики, прогресс срока; `plan_version` и `documents` — плашка диалога удаления на S2 (AG-0031). Считает сервер на дату запроса, у завершённого дела — на дату `archived_at` (AG-0031); только чтение, в `facts` нет, в модель не уходит. У черновика — нули и `null`. Главное состояние карточки — `next_action`, счётчики — остальные состояния того же дела.

    """

    debtor_short_name: Annotated[
        str | None,
        Field(
            description="«Фамилия И. О.» из `facts.debtor.full_name`; `null` — имя не заполнено. Единственное ПДн списка дел: в модель не уходит, в логи prod не пишется.\n"
        ),
    ]
    submissions: Annotated[
        int,
        Field(
            description="Сколько подач в деле (`facts.submissions[]`) — «· N подач» у полной карточки.",
            ge=0,
        ),
    ]
    plan_version: Annotated[
        int | None,
        Field(
            description="Версия текущего плана — строка «План, версия N» в диалоге удаления (AG-0031); `null` — плана нет.\n",
            ge=1,
        ),
    ]
    documents: Annotated[
        int,
        Field(
            description="Сколько документов в текущем плане — строка «N документов» в диалоге удаления (AG-0031); `0` — плана нет. Считаются показанные: `overdue_documents` шага — только при прошедшем сроке шага, как на S3 и S8 (D83, D89).\n",
            ge=0,
        ),
    ]
    counts: Counts1
    nearest_reply: Annotated[
        NearestReply | None,
        Field(
            description="Ближайший срок ответа среди подач `waiting` и `check` — подпись «ответ до D» и прогресс «N из M» у полной карточки; `null` — таких подач нет (в том числе когда все ждущие — `in_transit`).\n"
        ),
    ]
    facts_updated_at: Annotated[
        AwareDatetime | None,
        Field(
            description="Последнее изменение `facts` — «факты изменились D» у `plan_status: stale`.\n"
        ),
    ]


class FollowUpAnswer1(BaseModel):
    """
    Ответ «да / нет / не знаю» с раскрытием под вариантом `QuestionFollowUp.on_value` (AG-0027, D66). Форма — по виду раскрытия, ровно один ключ кроме `status`: `period` — `year_period` (`YearPeriod`) и `month_period` (`MonthPeriod`); `date` — дата; `text` — свободный текст (AG-0036, D74). Раскрытие не `null` только при `status` = `on_value`; поле необязательное внутри раскрытия — `null` и при нём. Поле `facts` с этим объектом заполнено, когда `status` не `null` (architecture §7.7).

    """

    model_config = ConfigDict(
        extra="forbid",
    )
    status: Literal["yes", "no", "unknown"]
    period: YearPeriod | MonthPeriod | None


class FollowUpAnswer(RootModel[FollowUpAnswer1 | FollowUpAnswer2 | FollowUpAnswer3]):
    root: Annotated[
        FollowUpAnswer1 | FollowUpAnswer2 | FollowUpAnswer3,
        Field(
            description="Ответ «да / нет / не знаю» с раскрытием под вариантом `QuestionFollowUp.on_value` (AG-0027, D66). Форма — по виду раскрытия, ровно один ключ кроме `status`: `period` — `year_period` (`YearPeriod`) и `month_period` (`MonthPeriod`); `date` — дата; `text` — свободный текст (AG-0036, D74). Раскрытие не `null` только при `status` = `on_value`; поле необязательное внутри раскрытия — `null` и при нём. Поле `facts` с этим объектом заполнено, когда `status` не `null` (architecture §7.7).\n"
        ),
    ]


class Response(BaseModel):
    """
    Только при `kind: response` — ответ пристава по подаче. Нажатие — «Мои подачи».
    """

    submission_id: UUID
    template_id: Annotated[
        str,
        Field(
            description="Внутренний id документа каталога — префикс типа и `snake_case` (D18).",
            examples=["complaint_osp_head"],
            pattern="^(req|pet|complaint|claim|notice)_[a-z0-9_]+$",
        ),
    ]
    response: Annotated[
        Literal["refusal", "formal_reply", "certificate", "notice", "fulfilled"],
        Field(description="Как `facts.submissions[].response`, без `none`."),
    ]
    appeal_due_at: Annotated[
        date_aliased | None,
        Field(
            description="Срок жалобы — `SubmissionTrack.due_at` при `appeal`, иначе `null`."
        ),
    ]


class DocumentPrepared(BaseModel):
    """
    Только при `kind: document_prepared` — пользователь скачал документы или поделился ими (`markDocumentsPrepared`, К-5). Один документ — «Подготовлен документ «…»», нажатие — S9 документа (нет в текущем плане — S9 «из каталога»); больше одного — «Подготовлены документы (N шт.)», нажатие — S8. Скачал или поделился — в событии нет: подписи у строки нет.

    """

    template_ids: Annotated[list[TemplateId], Field(min_length=1)]


class DocumentsPreparedRequest(BaseModel):
    """
    Тело `markDocumentsPrepared`. В модель не уходит, ПДн нет.
    """

    template_ids: Annotated[
        list[TemplateId],
        Field(
            description="Один документ — S9 и строка S8; «Скачать все» — документы, попавшие в архив. `template_id` вне каталога — `422`.\n",
            min_length=1,
        ),
    ]
    action: Annotated[
        Literal["download", "share"],
        Field(
            description="`share` — только S9, один документ. В событие не попадает и в склейке не участвует.\n"
        ),
    ]
    local_date: Annotated[
        date_aliased,
        Field(
            description="Дата на устройстве — день склейки. S10 группирует ленту по локальному дню, день сервера (UTC) с ним расходится.\n"
        ),
    ]


class Document(BaseModel):
    id: UUID
    case_id: UUID
    plan_id: UUID | None
    template_id: Annotated[
        str,
        Field(
            description="Внутренний id документа каталога — префикс типа и `snake_case` (D18).",
            examples=["complaint_osp_head"],
            pattern="^(req|pet|complaint|claim|notice)_[a-z0-9_]+$",
        ),
    ]
    status: Literal["missing_fields", "ready"]
    missing_fields: Annotated[
        list[MissingField],
        Field(
            description="Незаполненные поля шаблона для дозаполнения на S9 (AG-0021): обязательные и необязательные с условным абзацем, в порядке шаблона. `status: missing_fields` — есть хотя бы одно обязательное; при `ready` — пусто. Состав и тексты — из шаблона клиента 🔒, не модели.\n"
        ),
    ]
    generated_at: AwareDatetime | None
    file: Annotated[
        FileLink | None,
        Field(
            description="Ссылка на .docx при `ready`; при `missing_fields` — `null`."
        ),
    ]


class CatalogItem(BaseModel):
    id: Annotated[
        str,
        Field(
            description="Внутренний id документа каталога — префикс типа и `snake_case` (D18).",
            examples=["complaint_osp_head"],
            pattern="^(req|pet|complaint|claim|notice)_[a-z0-9_]+$",
        ),
    ]
    title: str
    category: Annotated[str, Field(examples=["base_petitions"])]
    addressee: Annotated[
        Literal["osp", "ufssp", "fssp", "prosecutor", "court", "fns", "other"],
        Field(
            description="Приложение читает для подсказки о подаче на S8 (AG-0044, D77; D89): `court` — суд; `osp`, `ufssp`, `fssp` и незнакомое значение — ОСП (срок ответа 13 рабочих дней); `prosecutor`, `fns`, `other` — без подсказки: у прокуратуры и ведомств не 13, а «до 30 дней» текстом шага."
        ),
    ]
    addressee_variants: Annotated[
        list[Literal["osp", "ufssp", "fssp", "prosecutor", "court", "fns", "other"]]
        | None,
        Field(
            description="Мультиадресатные документы — один шаблон, рендер по числу адресатов (D19)."
        ),
    ]
    applicable_when: str
    not_applicable_when: str | None
    required_fields: Annotated[
        list[str], Field(description="Пути в `facts`, обязательные для шаблона.")
    ]
    optional_blocks: list[str]
    has_template: Annotated[
        bool,
        Field(
            description="`false` — документ в каталоге есть, шаблона пока нет: «шаблон готовится», S9-wait (D21, D61)."
        ),
    ]
    version: int
    purpose: Annotated[
        str,
        Field(
            description="Паспорт документа на S9, строка «Зачем» (AG-0021). Текст клиента 🔒."
        ),
    ]
    how_to_submit: Annotated[
        str,
        Field(
            description="Строка «Как подать» на S9 (AG-0021). Текст клиента 🔒: только лично и почтой, без Госуслуг (правила клиента §4.5).\n"
        ),
    ]
    response_term: Annotated[
        str | None,
        Field(
            description="Строка «Срок ответа» на S9 — готовый текст бейджа («13 рабочих дней», «сутки»), не число (AG-0021). Текст клиента 🔒; `null` — строки нет.\n"
        ),
    ]
    when_to_submit: Annotated[
        str | None,
        Field(
            description="Строка «Когда подавать» на S9-wait вместо срока ответа (AG-0021). Текст клиента 🔒; `null` — строки нет.\n"
        ),
    ]


class Question(BaseModel):
    id: Annotated[
        str,
        Field(
            description="Id вопроса банка — `q<блок>_<номер>` по нумерации клиента (D18).",
            examples=["q5_1"],
            pattern="^q[0-9]+_[0-9]+$",
        ),
    ]
    block: Annotated[
        str,
        Field(
            description="Группа вопроса. Для вопросов спецблока — id блока из `blocks[]` банка: по нему S7 блока собирает вопросы (AG-0036, D74). Остальные значения — группы базового банка (`debt`, `debtor`, `bailiff`…), в `blocks[]` их нет.\n",
            examples=["debtor"],
        ),
    ]
    text: str
    type: Annotated[
        Literal[
            "single", "multi", "text", "number", "date", "period", "region", "fields"
        ],
        Field(
            description="`fields` — несколько текстовых полей в одной карточке (AG-0027, D66). Незнакомое значение клиент показывает карточкой без полей ввода с единственным «Не знаю».\n"
        ),
    ]
    options: Annotated[
        list[QuestionOption],
        Field(
            description="Варианты для `single` и `multi`; для остальных типов — пусто."
        ),
    ]
    fields: Annotated[
        list[QuestionField] | None,
        Field(
            description="Поля карточки `fields`, у остальных типов — пусто или нет ключа (AG-0027). `type: fields` с пустым списком клиент показывает как незнакомый тип.\n"
        ),
    ] = None
    follow_up: Annotated[
        QuestionFollowUp | None,
        Field(
            description="Раскрытие под вариантом `single` (AG-0027): при выборе `on_value` под ним появляется поле вида `type`, ответ — `FollowUpAnswer`. У `multi` — только вид `text` («Другое»), ответ — `MultiFollowUpAnswer` (AG-0036, D74). Незнакомый `type` — вопрос без ввода с единственным «Не знаю», ответ `null` (ревью AG-0027).\n"
        ),
    ] = None
    show_if: Annotated[
        QuestionShowIf | None,
        Field(
            description="Условие показа внутри блока — «(Показывать, если …)» клиента (AG-0036, D74): вопрос виден, когда ответ на `question_id` — один из `values` (у `multi` — среди отмеченных). Условие не выполнено или вопрос `question_id` скрыт сам — вопрос не показывается и не отвечается. Исключение (AG-0054, D89): вопрос `question_id` — `ask_when: on_demand`, его нет среди вопросов хода и он не отвечен в `facts` — условие не проверяется, если не скрыт сам `question_id` по своей цепочке `show_if` (по тем же правилам, с ответами из `facts`): `q12_3` при входе в «Арест» виден, пока опросник не пройден, и скрыт после «Арест — Нет» (`q12_9` скрыт за `q12_7`). Ответы на вопросы `on_demand` из `facts` в `show_if` учитываются и при входе в блок, и в «Пройти заново». Решает клиент на S7 блока, то же правило — у `TurnValidator`; модели — подсказка, как `ask_when`. Нет ключа или `null` — показывается всегда.\n"
        ),
    ] = None
    field: Annotated[
        str,
        Field(
            description="Путь в `facts`, куда ложится ответ.",
            examples=["debtor_profile.employment"],
        ),
    ]
    ask_when: Annotated[
        str,
        Field(
            description="Подсказка модели (`always`, `in_block`, `if:enforcement.status==active`); решает модель. Исключения — их разбирает и клиент: `on_reply` (AG-0043, D75) — вопрос не задаётся при входе в блок, его задаёт модель `need_info` с `block_id`, когда пришёл ответ ведомства (ответ Росимущества); `on_demand` (AG-0054, D89) — вопрос задаёт только кнопка шага плана (`PlanStep.ask`): ни при входе в блок, ни в «Пройти заново», ни в `need_info` модели его нет («Отметьте, что пришло» в 157 УК, опросник «Ареста», «Получил определение» в 5.35.1).\n"
        ),
    ]


class BlockInstruction(BaseModel):
    """
    Инструкция клиента в шаге (AG-0047, D82). Вид задаёт сама инструкция: `steps` не пусты — кнопка «{title}» в шаге и шит с пронумерованными шагами; иначе — плашка с `text` в шаге. Тексты клиента 🔒 — дословно; связки шагов — «наш текст» (README банка).

    """

    id: Annotated[str, Field(examples=["rosim_request"], pattern="^[a-z][a-z0-9_]*$")]
    title: Annotated[
        str,
        Field(
            description="Подпись кнопки в шаге; у плашки — не показывается.",
            examples=["Как подать обращение в ТУ Росимущества"],
        ),
    ]
    subtitle: Annotated[
        str | None,
        Field(
            description="Подзаголовок шита.",
            examples=["В ТУ Росимущества вашего региона"],
        ),
    ] = None
    text: Annotated[
        str | None, Field(description="Текст плашки в шаге — как есть, без разметки.")
    ] = None
    steps: Annotated[
        list[Step] | None,
        Field(
            description="Шаги шита по порядку; нет ключа — пусто, инструкция — плашка."
        ),
    ] = None
    note: Annotated[str | None, Field(description="Строка-совет под шагами шита.")] = (
        None
    )
    link: Annotated[
        Literal[
            "fssp_osp_search",
            "fssp_ip_database",
            "rosim_regional",
            "torgi_gov_lots",
            "alimony_indexation_calc",
            "rosstat_salaries",
            "penalty_calc",
            "fssp_wanted_search",
            "admin_claim_guide",
        ]
        | None,
        Field(
            description="Сайт инструкции — кнопка «Открыть сайт …» внизу шита; у плашки — к сайтам шага. Незнакомый id — без кнопки."
        ),
    ] = None


class PlanBlock(BaseModel):
    block_id: Annotated[
        str,
        Field(
            description="Id спецблока — `QuestionBank.blocks[].id`, латиница `snake_case` (AG-0036, D74). Незнакомый клиенту id (банк в кэше старше плана) — блок не показывается.\n",
            examples=["koap_5_35_1"],
            pattern="^[a-z][a-z0-9_]*$",
        ),
    ]
    state: Annotated[
        Literal["in_plan", "closed"],
        Field(
            description="Незнакомое значение клиент читает как `unknown` и показывает блок «не начат» (D15).\n"
        ),
    ]
    reason_code: Annotated[
        str | None,
        Field(
            description="Только при `closed`: код из `QuestionBank.blocks[].closed_reasons` этого блока — причину на S8 пишет текст клиента из банка, а не модель (запрет 3). Код вне банка отбрасывает валидатор; при `in_plan` — `null`.\n",
            examples=["no_grounds"],
        ),
    ]
    warnings: Annotated[
        list[PlanWarning] | None,
        Field(
            description='Предупреждения блока — вверху его раздела на S8, над первым шагом (AG-0047, D83). Код — из `QuestionBank.blocks[].notes` этого блока, `text: ""`: заголовок и текст — клиента из банка (D82). Сейчас один код — `pretrial_not_passed` у `admin_claim` при `blocks.admin_claim.appeal_levels` ∈ `none` | `osp_only` (правило 1, К-10). Код вне `notes` блока отбрасывает валидатор; только при `in_plan`. Кода нет в банке клиента и текст пустой — предупреждения нет. Нет ключа — пусто.\n'
        ),
    ] = None


class PlanStep(BaseModel):
    n: Annotated[int, Field(ge=1)]
    kind: Literal["action", "document", "wait", "check"]
    phase: Annotated[
        Literal["now", "later", "if"],
        Field(
            description="Фаза шага: `now` — сейчас, `later` — потом, `if` — по условию. Ставит модель по правилам клиента; `if` ⇔ `condition` не `null` — проверяет валидатор (architecture §7.7). Добавлено в AG-0015 (D54). С AG-0034 S8 по `phase` не группирует — шаги идут подряд по `n`, ветка видна по `condition` (D73, Q37 закрыт); поле остаётся для модели и валидатора.\n"
        ),
    ]
    title: str
    body: Annotated[str, Field(max_length=600)]
    documents: list[TemplateId]
    overdue_documents: Annotated[
        list[TemplateId] | None,
        Field(
            description="Документы, которые S8 показывает в шаге только при прошедшем сроке шага — посчитанная дата `deadline` раньше сегодняшней (AG-0047, D83): ходатайство о восстановлении срока у иска (правило 2 «Административного иска»). Подаются вместе с документами шага, а не отдельным шагом. Срок не посчитан или не прошёл — их нет на экране и в «Скачать все». Тоже входят в `Plan.documents` и `missing_fields`: показ без нового хода, `missing_fields` бэкенд считает заранее. Из каталога и только у шага с `deadline` — проверяет валидатор. Нет ключа — пусто.\n"
        ),
    ] = None
    condition: StepCondition | None
    deadline: Deadline | None
    howto_id: Annotated[
        str | None,
        Field(
            description="Инструкция клиента в шаге — id из `QuestionBank.blocks[].instructions` (сначала блок шага, затем весь банк; AG-0047, D82). Вид задаёт инструкция: без `steps` — плашка с текстом в шаге, со `steps` — кнопка «{title}» и шит. Тексты — из банка, модель их не пишет (запрет 3). Вне банка — отбрасывает валидатор; клиенту незнакомый — шаг без инструкции. Нет ключа — `null`.\n",
            examples=["lot_search"],
        ),
    ] = None
    block_id: Annotated[
        BlockId | None,
        Field(
            description="Шаг спецблока — метка с названием блока на S8; у базовых шагов `null` (AG-0036, D74). Из банка и из `blocks[]` плана со `state: in_plan` — проверяет валидатор. Нет ключа — `null`: старые версии плана. Шаги блока вливаются в общий список `steps` по `n`.\n"
        ),
    ] = None
    warnings: Annotated[
        list[PlanWarning] | None,
        Field(
            description="Предупреждения внутри шага — коды `lawyer_required`, `state_fee` (AG-0036, D74). Нет ключа — пусто.\n"
        ),
    ] = None
    checklist_id: Annotated[
        str | None,
        Field(
            description="Чек-лист только для чтения — id из `QuestionBank.blocks[].checklists` блока шага (`block_id`); пункты — тексты клиента из банка, модель их не пишет (AG-0036, D74). Вне банка — отбрасывает валидатор.\n",
            examples=["deal_evidence"],
        ),
    ] = None
    links: Annotated[
        list[
            Literal[
                "fssp_osp_search",
                "fssp_ip_database",
                "rosim_regional",
                "torgi_gov_lots",
                "alimony_indexation_calc",
                "rosstat_salaries",
                "penalty_calc",
                "fssp_wanted_search",
                "admin_claim_guide",
            ]
        ]
        | None,
        Field(
            description="Сайты для инструкции шага — «Открыть сайт», не больше двух. Только id: адреса зашиты в приложении (`PlanLinks`, как `IntakeLinks` и `DocumentLinks`). Незнакомый id клиент пропускает (AG-0036, D74). Нет ключа — пусто.\n",
            max_length=2,
        ),
    ] = None
    go_to_block: Annotated[
        BlockId | None,
        Field(
            description="Шаг перехода «Перейти к блоку …» — S7 вопросов этого блока, ход с `block_id` (157 УК → 5.35.1, «Расчёт верный» → «Неустойка»). Из банка — проверяет валидатор; незнакомый клиенту — шаг без кнопки (AG-0036, D74).\n"
        ),
    ] = None
    switch_status: Annotated[
        Literal["not_opened"] | None,
        Field(
            description="Смена статуса производства дела с S8 — действие «Изменить статус на «Не возбуждено»» в слоте `action` шага (К-35 в, AG-0048, D84): шаг «Заявление о возбуждении производства по дубликату», когда лист потеряли приставы. Только `not_opened` и только при `facts.enforcement.status: closed` — иначе `null`, проверяет валидатор. Приложение показывает диалог смены статуса и открывает анкету дела на шаге 1; запись — одним `patchCaseFacts` в конце анкеты. Незнакомое клиенту значение — шаг без действия. В архиве и в прежней версии плана действия нет. Нет ключа — `null`.\n"
        ),
    ] = None
    alternatives: Annotated[
        list[StepAlternative] | None,
        Field(
            description="Выбор пути — один шаг с двумя вариантами «или» («Административный иск ИЛИ иск об определении задолженности»). Пусто — шаг без выбора; иначе ровно два — проверяет валидатор. Документы вариантов тоже в `documents` плана (AG-0036, D74). Нет ключа — пусто.\n",
            max_length=2,
        ),
    ] = None
    ask: Annotated[
        list[QuestionId] | None,
        Field(
            description="Шаг-отметка «по кнопке» (AG-0054, D89): кнопка шага открывает S7 блока шага (`block_id`) с этими вопросами и зависимыми от них по `show_if` — отвеченные задаются заново с прежними ответами; ответ — ход блока `{block_id, answers}`, вопросы набора, скрытые `show_if`, уходят `null`. Только вопросы банка блока шага с `ask_when: on_demand` — проверяет валидатор. «Отметьте, что пришло» в 157 УК, «Проверьте, что сделал пристав» в «Аресте», «Получил определение» в 5.35.1 КоАП. В архиве и в завершённом деле кнопки нет; незнакомые клиенту id S7 пропускает. Нет ключа — пусто.\n"
        ),
    ] = None
    not_before: Annotated[
        Deadline | None,
        Field(
            description="Когда по закону можно жаловаться (AG-0054, D89): жалоба доступна сразу, а пока посчитанная дата не прошла (сегодня — не позже неё), на шаге плашка `not_expired_yet` из `QuestionBank.blocks[].notes` блока шага (ответ клиента 7в, ⏳ Q102). Дата не посчитана — плашки нет. Срок шага, бейдж и «ближайший срок» не меняет. Жалобы «Ареста» по ст. 80, 85, 87 ФЗ-229. Нет ключа — `null`.\n"
        ),
    ] = None


class Enforcement(BaseModel):
    """
    Исполнительное производство. Состав полей зависит от `status` — его спрашивает первый шаг анкеты (AG-0034, D73): `active` — номер, даты, пристав, ОСП; `closed` — то же с `closed_at` и вопросами окончания (`closed_reason`, `writ_lost`, `closing_order_on_hand`); `not_opened` — «Подача листа». Поля чужой ветки на пройденном шаге уходят `null` (D47). Маршрут `not_opened` — по `writ_sent`, его спрашивает тот же шаг 1 (AG-0048, D84): `true` — только `writ_channel` и `writ_received_at`, стороны, ИД и ОСП анкета не спрашивает и не пишет (`region`, `osp`, `osp_head_name` — `null`); `false` и без ответа — стороны, ИД, ОСП с начальником и `debtor_profile.known_info`. Долг (`debt`) в `not_opened` не спрашивается и анкетой не пишется — ключа нет, прежнее значение остаётся.

    """

    model_config = ConfigDict(
        extra="forbid",
    )
    status: Literal["not_opened", "active", "closed", "unknown"] | None = None
    number: str | None = None
    opened_at: date_aliased | None = None
    closed_at: date_aliased | None = None
    region: Annotated[
        str | None,
        Field(
            description="Код региона, например `77`; уходит в модель. Обязателен в анкете (S4.4, ответ клиента 3.2 от 14.10.2026; D67); `null` — только у дел, заведённых до AG-0028: клиент возвращает такое дело на S4.4.\n"
        ),
    ] = None
    osp: Osp | None = None
    ufssp: Annotated[
        Ufssp | None,
        Field(
            description="ГУФССП региона — адресат жалобы 2-го уровня и заявления о служебной проверке (ответ клиента 3). Название и адрес вводит взыскатель на S9 полями `missing_fields` с плашкой `ufssp_instruction`; бэкенд название по `region` не подставляет (ответ клиента 3.2 от 14.10.2026; пересмотр D65 в D67).\n"
        ),
    ] = None
    bailiff_name: str | None = None
    osp_head_name: str | None = None
    ufssp_head_name: str | None = None
    in_fssp_database: Literal["yes", "no", "unknown"] | None = None
    writ_sent: Annotated[
        bool | None,
        Field(
            description="«Вы уже направляли исполнительный лист в ОСП?» — только при `status: not_opened` (AG-0034, D73); с AG-0048 спрашивается на шаге 1 раскрытием и задаёт маршрут анкеты (D84). Не `true` — `writ_channel` и `writ_received_at` уходят `null`.\n"
        ),
    ] = None
    writ_channel: Annotated[
        Literal["in_person", "post"] | None,
        Field(
            description="Каким способом лист направлен в ОСП: `in_person` — канцелярия под штамп, `post` — почта заказным с уведомлением; значения — как у `submissions[].channel` (AG-0034, D73). Только при `writ_sent: true`.\n"
        ),
    ] = None
    writ_received_at: Annotated[
        date_aliased | None,
        Field(
            description="Дата получения листа службой судебных приставов (штамп канцелярии или вручение почтой), не позже сегодняшней. От неё клиент считает срок возбуждения — `Deadline.from: writ_received`; в compact бэкенд добавляет вычисляемые `writ_initiation_due_at` и `writ_initiation_expired` (architecture §7.3, D13). Только при `writ_sent: true` (AG-0034, D73).\n"
        ),
    ] = None
    closed_reason: Annotated[
        Literal["actual_execution", "sent_to_employer", "impossible", "unknown"] | None,
        Field(
            description="Основание окончания: `actual_execution` — фактическое исполнение, `sent_to_employer` — документы направлены для удержания на работу, `impossible` — невозможность взыскания, `unknown` — «не знаю». Только при `status: closed` (AG-0034, D73).\n"
        ),
    ] = None
    writ_lost: Annotated[
        Literal["bailiffs", "creditor", "no"] | None,
        Field(
            description="«Терялся ли исполнительный лист?»: `bailiffs` — потеряли приставы, `creditor` — потерял взыскатель, `no` — нет. Только при `status: closed` (AG-0034, D73).\n"
        ),
    ] = None
    closing_order_on_hand: Annotated[
        Literal["yes", "no", "unknown"] | None,
        Field(
            description="«Есть ли на руках постановление об окончании?» — только при `status: closed` (AG-0034, D73).\n"
        ),
    ] = None


class Debt(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    amount: float | None = None
    approximate: bool | None = None
    period: Period | None = None
    has_calc_order: Literal["yes", "no", "unknown"] | None = None
    calc_date: date_aliased | None = None
    calc_requested: Annotated[
        Literal["yes", "no"] | None,
        Field(
            description="Запрашивали ли помесячный расчёт — при `has_calc_order` ≠ `yes` (S4.4, AG-0024)."
        ),
    ] = None


class Administrative(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    status: Literal["yes", "no", "unknown"] | None = None
    date: date_aliased | None = None
    works_served: Annotated[
        Literal["yes", "no", "unknown"] | None,
        Field(
            description="Отработал ли обязательные работы — «Отработал / Не отработал / Не знаю» (S4.6 и q17_2, К-36 б). `partial` и `not_assigned` убраны (AG-0048, D84): назначение работ спрашивает q17_1 блока «Контроль адм. наказания». Незнакомое значение клиент читает как `unknown`.\n"
        ),
    ] = None


class Criminal(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    status: Literal["yes", "no", "unknown"] | None = None
    date: date_aliased | None = None
    punishment: Annotated[
        str | None, Field(description="Свободный текст — может содержать ПДн (D93).")
    ] = None


class Liability(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    administrative: Administrative | None = None
    criminal: Criminal | None = None
    penalty_claimed: Annotated[
        FollowUpAnswer1 | FollowUpAnswer2 | FollowUpAnswer3 | None,
        Field(
            description="Взыскивали ли неустойку и за какой период — q14_2 блока «Неустойка», `FollowUpAnswer` с `month_period` (AG-0036, D74). До AG-0036 — набросок `{status: yes|no|planned, period: Period}`, которого никто не писал.\n"
        ),
    ] = None


class PropertyItem(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    kind: Literal["car", "apartment", "house", "land", "llc_share", "other"]
    description: Annotated[
        str | None,
        Field(
            description="Вид и год без марки и госномера — «легковой автомобиль, 2019»; уходит в модель. Если это свободный ввод — ⏳ Q22.\n"
        ),
    ] = None
    details: Annotated[
        str | None,
        Field(description="Марка, госномер, реквизиты доли — только в документ."),
    ] = None
    address: str | None = None
    owner: Literal["debtor", "spouse", "unknown"] | None = None
    arrested: Literal["yes", "no", "unknown"] | None = None
    arrest_date: date_aliased | None = None
    valuation: float | None = None


class DebtorProfile(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    known_info: Annotated[
        str | None,
        Field(
            description="«Что известно о работе и имуществе» — необязательное многострочное поле анкеты (К-34, AG-0048, D84). Заполняется только при `enforcement.status: not_opened` и `enforcement.writ_sent: false`, иначе `null`; пустое — `null`. Свободный текст с ПДн (D93): в модель не уходит, только в документ (место в шаблонах — ⏳ клиенту).\n",
            max_length=500,
        ),
    ] = None
    employment: Annotated[
        Literal[
            "official",
            "unofficial",
            "pension",
            "official_and_pension",
            "disabled",
            "unemployed",
            "hidden_income",
            "unknown",
        ]
        | None,
        Field(
            description="`official_and_pension` — работает официально и получает пенсию (правило клиента 12; S4.6, AG-0025). `disabled` анкета не предлагает.\n"
        ),
    ] = None
    has_property: Annotated[
        Literal["movable", "real", "both", "no", "unknown"] | None,
        Field(
            description="Есть ли имущество — движимое, недвижимое, и то, и другое (S4.6, AG-0025)."
        ),
    ] = None
    is_entrepreneur: Literal["ip", "llc_director", "no", "unknown"] | None = None
    declared_income: Literal["mrot", "below_mrot", "minimal", "unknown"] | None = None
    has_llc_share: Literal["yes", "no", "unknown"] | None = None
    drives_car: Literal["yes", "no", "unknown"] | None = None
    new_marriage: Literal["yes", "no", "unknown"] | None = None
    spouse_property: Annotated[
        Literal["yes", "no", "unknown"] | None,
        Field(
            description="Есть ли имущество на супругу — при `new_marriage` = `yes` (S4.6, AG-0025)."
        ),
    ] = None
    spouse_property_kinds: Annotated[
        list[Literal["car", "apartment", "house", "land", "dacha"]] | None,
        Field(
            description="Виды имущества на супругу — при `spouse_property` = `yes`; необязательно (S4.6, AG-0025).\n"
        ),
    ] = None
    pension_kind: Annotated[
        Literal["old_age", "disability", "military"] | None,
        Field(
            description="Вид пенсии — вопрос S7 q5_8 (ответ клиента 5, AG-0027). «Не знаю» в вариантах нет (⏳ Q59 К5): «Не знаю» на S7 уходит `null`.\n"
        ),
    ] = None
    sick_leave: Annotated[
        FollowUpAnswer1 | FollowUpAnswer2 | FollowUpAnswer3 | None,
        Field(
            description="Уходил ли должник на больничный, период годами — q5_9 (ответ клиента 7, AG-0027)."
        ),
    ] = None
    tax_deductions: Annotated[
        FollowUpAnswer1 | FollowUpAnswer2 | FollowUpAnswer3 | None,
        Field(
            description="Получал ли должник налоговые вычеты, период годами — q5_10 (ответ клиента 7, AG-0027)."
        ),
    ] = None
    rents_out: Annotated[
        Literal["yes", "no", "unknown"] | None,
        Field(
            description="Сдаёт ли должник имущество в аренду — q5_11; реквизиты договора — поля S9 (ответ 8, AG-0027)."
        ),
    ] = None
    property_other_region: Annotated[
        Literal["yes", "no", "unknown"] | None,
        Field(
            description="Есть ли имущество в другом регионе — q5_12; адрес — поле S9, PII (AG-0027)."
        ),
    ] = None
    license_exceptions: Annotated[
        list[
            Literal[
                "debt_under_10k",
                "not_driving",
                "poor_transport_access",
                "driving_main_income",
                "disabled_debtor",
                "disabled_dependent",
            ]
        ]
        | None,
        Field(
            description="Исключения для ограничения специального права (правило клиента 10, ответ 6) — q5_13. `[]` — «Ничего из этого», `null` — «Не знаю» или не спрашивали. Список клиента 🔒, `value` — предложение фронта (⏳ Q59 К1, К2).\n"
        ),
    ] = None
    new_children: Literal["yes", "no", "unknown"] | None = None
    abroad: Annotated[
        Literal["no", "lives", "works", "residence_permit", "unknown"] | None,
        Field(
            description="Любое значение, кроме `no`, ведёт к `stop` (architecture §7.4, блок 10)."
        ),
    ] = None
    wanted: Literal["yes", "no", "unknown"] | None = None
    hiding_signs: Annotated[
        Literal["bailiff_says_missing", "self_hiding", "not_appearing", "no", "unknown"]
        | None,
        Field(
            description="Признаки, что скрывается — S4.6 и q4_2 блока «Розыск». `not_appearing` — «не приходит в отдел, не привлекается к ответственности», вариант блока (AG-0036, D74); S4.6 его не предлагает.\n"
        ),
    ] = None


class ArrestSale(BaseModel):
    """
    Блок «Арест и реализация», q12_1…q12_9; опросник «Проверьте, что сделал пристав» — q12_7, q12_8, q12_5, q12_9 и зависимые q12_3, q12_4 (`ask_when: on_demand`, ответы клиента 27.11, AG-0054, D89).

    """

    model_config = ConfigDict(
        extra="forbid",
    )
    property_kinds: list[Literal["car", "real_estate", "land"]] | None = None
    has_details: Literal["yes", "no", "unknown"] | None = None
    auction_stage: (
        Literal[
            "first_running",
            "first_failed",
            "repeat_running",
            "repeat_failed",
            "unknown",
        ]
        | None
    ) = None
    keep_offer_received: Annotated[
        FollowUpAnswer1 | FollowUpAnswer2 | FollowUpAnswer3 | None,
        Field(
            description="`FollowUpAnswer` с `date` — дата получения уведомления под «Да» (К-16 (б), банк v3, AG-0043).\n"
        ),
    ] = None
    appraisal_agreed: Annotated[
        Literal["yes", "no", "unknown"] | None,
        Field(
            description="Согласен ли взыскатель с оценкой — q12_5 (К-16 (г)); с банка v5 — в опроснике под «Оценка проведена — Да», `ask_when: on_demand` (до v5 — `on_reply`).\n"
        ),
    ] = None
    rosim_reply: Annotated[
        Literal["docs_missing", "objective_reasons", "no_reply"] | None,
        Field(
            description="Что ответило Росимущество — q12_6, `ask_when: on_reply` (К-16 (г)): `docs_missing` — пристав не дослал или не оформил документы, `objective_reasons` — объективные причины приостановки, `no_reply` — не ответило.\n"
        ),
    ] = None
    arrest_imposed: Annotated[
        FollowUpAnswer1 | FollowUpAnswer2 | FollowUpAnswer3 | None,
        Field(
            description="Арест наложен — q12_7, `FollowUpAnswer` с `date` — дата наложения ареста под «Да»: отсчёт срока жалобы по ст. 85 ФЗ-229 (`Deadline.from: arrest_imposed`, ⏳ Q102; AG-0054, D89).\n"
        ),
    ] = None
    appraisal_done: Annotated[
        FollowUpAnswer1 | FollowUpAnswer2 | FollowUpAnswer3 | None,
        Field(
            description="Оценка проведена — q12_8 при `arrest_imposed.status: yes`, `FollowUpAnswer` с `date` — дата оценки под «Да»: отсчёт сроков оспаривания оценки и жалобы по ч. 6 ст. 87 ФЗ-229 (`Deadline.from: appraisal_done`, ⏳ Q102; AG-0054, D89).\n"
        ),
    ] = None
    auction_transferred: Annotated[
        Literal["yes", "no", "unknown"] | None,
        Field(
            description="Передано на торги — q12_9 при `appraisal_done.status: yes` (AG-0054, D89)."
        ),
    ] = None


class DebtCalc(BaseModel):
    """
    Блок «Расчёт задолженности», q13_1…q13_3.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    agreement: Literal["wrong", "correct", "unknown"] | None = None
    errors: Annotated[
        MultiFollowUpAnswer | None,
        Field(
            description="`MultiFollowUpAnswer`: `values` — из `debt_cut`, `fake_payments`, `fixed_not_indexed`, `arithmetic`, `income_understated`, `hidden_income`, `other`; `text` — «Другое», свободный текст с ПДн (D93). В модель уходит только `values` (architecture §7.3).\n"
        ),
    ] = None
    moved_region: Literal["yes", "no", "unknown"] | None = None


class Penalty(BaseModel):
    """
    Блок «Неустойка», q14_1; q14_2 — `liability.penalty_claimed`.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    has_monthly_calc: Literal["yes", "no", "unknown"] | None = None


class Koap5351(BaseModel):
    """
    Блок «5.35.1 КоАП», q15_1…q15_3.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    unpaid_3_months: Literal["yes", "no", "unknown"] | None = None
    liable_last_year: Annotated[
        Literal["yes", "no", "unknown"] | None,
        Field(
            description="Привлекался ли за последний год — q15_2 без даты (К-28, банк v3, AG-0043). До v3 — `FollowUpAnswer` с датой постановления; старое значение-объект считается отвеченным (architecture §7.4).\n"
        ),
    ] = None
    ruling_received: Annotated[
        FollowUpAnswer1 | FollowUpAnswer2 | FollowUpAnswer3 | None,
        Field(
            description="Получено новое определение по КоАП — q15_3, `ask_when: on_demand`, кнопка «Получил определение» в конце Пути Б (ответ клиента 2): `FollowUpAnswer` с `date` — дата получения определения под «Да», отсчёт 10 суток на жалобу в районный суд (`Deadline.from: ruling_received`; AG-0054, D89).\n"
        ),
    ] = None


class Uk157(BaseModel):
    """
    Блок «157 УК», q16_2, q16_3, q16_5…q16_7; q16_1 — `liability.administrative.status` (банк v3, AG-0043; до v3 — объект `liability.administrative` с датой). q16_4 «Вынесен ли приговор» убран в банке v5 (AG-0054, D89): прежнее поле `sentenced` в старых делах игнорируется.

    """

    model_config = ConfigDict(
        extra="forbid",
    )
    within_year: Literal["yes", "no", "unknown"] | None = None
    unpaid_after: Literal["yes", "no", "unknown"] | None = None
    outcome: Annotated[
        Literal["refused", "case_opened", "sentenced", "no_reply", "unknown"] | None,
        Field(
            description="«Отметьте, что пришло» после заявления — q16_7, `ask_when: on_demand` (ответы клиента 27.11, AG-0054, D89): `refused` — отказ в возбуждении уголовного дела, `case_opened` — дело возбуждено или направлено в суд, `sentenced` — приговор вступил в силу, `no_reply` — ответа нет, `unknown` — не знаю.\n"
        ),
    ] = None
    punishment: Annotated[
        Literal["forced_labor", "correctional_labor", "other", "unknown"] | None,
        Field(
            description="Наказание по приговору — q16_5 при `outcome: sentenced` (К-30; «Не знаю» — ответы 27.11, AG-0054). Не путать с `liability.criminal.punishment` — свободным текстом анкеты (`x-pii: true`).\n"
        ),
    ] = None
    unpaid_after_sentence: Annotated[
        Literal["yes", "no", "unknown"] | None,
        Field(
            description="После осуждения снова не платит 3 месяца и более — q16_6 при `outcome: sentenced` (К-31)."
        ),
    ] = None


class PunishmentControl(BaseModel):
    """
    Блок «Контроль административного наказания», q17_1, q17_3; q17_2 — `liability.administrative.works_served` (`yes | no | unknown`, AG-0048).

    """

    model_config = ConfigDict(
        extra="forbid",
    )
    works_assigned: Literal["yes", "no", "unknown"] | None = None
    evading: Literal["yes", "no", "unknown"] | None = None


class TdsChange(BaseModel):
    """
    Блок «Изменение формы на ТДС», q18_1…q18_3.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    reason: Literal["mrot_job", "unemployed", "self_employed"] | None = None
    goal: Literal["fixed", "share_not_below_fixed", "unknown"] | None = None
    has_evidence: Literal["yes", "no", "unknown"] | None = None


class SpouseShare(BaseModel):
    """
    Блок «Выдел доли», q19_1…q19_5.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    property_kind: Literal["real_estate", "car", "both"] | None = None
    has_details: Literal["yes", "no", "unknown"] | None = None
    acquired: (
        Literal["during_marriage", "before_marriage", "after_divorce", "unknown"] | None
    ) = None
    applied: Literal["yes", "no", "unknown"] | None = None
    bailiff_reaction: Annotated[
        Literal["nothing", "refused", "arrested_no_claim", "claim_filed"] | None,
        Field(
            description="«Что сделал пристав?» по заявлению взыскателя — вопросы блоков «Выдел доли», «Оспаривание сделки», «Земельный участок» (AG-0036, D74). `arrested_no_claim` — только «Выдел доли».\n"
        ),
    ] = None


class DealChallenge(BaseModel):
    """
    Блок «Оспаривание сделки», q20_1…q20_5.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    deal_kind: Literal["sold", "gifted", "marriage_contract"] | None = None
    owner_now: Literal["spouse", "relative", "partner", "stranger"] | None = None
    learned: Annotated[
        Literal["recent", "long_ago"] | None,
        Field(description="`recent` — менее 3 лет назад, `long_ago` — более."),
    ] = None
    applied: Literal["yes", "no", "unknown"] | None = None
    bailiff_reaction: Annotated[
        Literal["nothing", "refused", "arrested_no_claim", "claim_filed"] | None,
        Field(
            description="«Что сделал пристав?» по заявлению взыскателя — вопросы блоков «Выдел доли», «Оспаривание сделки», «Земельный участок» (AG-0036, D74). `arrested_no_claim` — только «Выдел доли».\n"
        ),
    ] = None


class LandPlot(BaseModel):
    """
    Блок «Земельный участок», q21_1…q21_4.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    has_details: Literal["yes", "no", "unknown"] | None = None
    registration_ban: Literal["yes", "no", "unknown"] | None = None
    applied: Literal["yes", "no", "unknown"] | None = None
    bailiff_reaction: Annotated[
        Literal["nothing", "refused", "arrested_no_claim", "claim_filed"] | None,
        Field(
            description="«Что сделал пристав?» по заявлению взыскателя — вопросы блоков «Выдел доли», «Оспаривание сделки», «Земельный участок» (AG-0036, D74). `arrested_no_claim` — только «Выдел доли».\n"
        ),
    ] = None


class AdminClaim(BaseModel):
    """
    Блок «Административный иск», q22_1…q22_3.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    violation: Literal["bailiff_inaction", "unlawful_order", "head_inaction"] | None = (
        None
    )
    appeal_levels: Literal["all_levels", "osp_ufssp", "osp_only", "none"] | None = None
    last_reply: Annotated[
        FollowUpAnswer1 | FollowUpAnswer2 | FollowUpAnswer3 | None,
        Field(
            description="Последний ответ пристава — q22_3 (К-12, банк v3, AG-0043): `FollowUpAnswer` с `date` — дата получения под `yes` («Ответ получен»); `no` — «Ответ не получен — бездействие», `date: null`. От даты считается срок иска.\n"
        ),
    ] = None


class Blocks(BaseModel):
    """
    Ответы на вопросы спецблоков (AG-0036, D74) — ветка на блок, ключ — `QuestionBank.blocks[].id`. Пишет ход (`answers` или `block_id`) по `field` вопроса; анкета их не касается, модель ядра их не разбирает. Вопросы, совпавшие с анкетой по тексту и вариантам, пишут в прежние поля (`debtor_profile.wanted`, `debtor_profile.hiding_signs`, `liability.administrative.status`, `liability.administrative.works_served`, `liability.penalty_claimed`), здесь их нет. Значения enum — предложение фронта, подписи — клиента 🔒. ПДн — только свободный текст `debt_calc.errors` (D93).

    """

    model_config = ConfigDict(
        extra="forbid",
    )
    arrest_sale: Annotated[
        ArrestSale | None,
        Field(
            description="Блок «Арест и реализация», q12_1…q12_9; опросник «Проверьте, что сделал пристав» — q12_7, q12_8, q12_5, q12_9 и зависимые q12_3, q12_4 (`ask_when: on_demand`, ответы клиента 27.11, AG-0054, D89).\n"
        ),
    ] = None
    debt_calc: Annotated[
        DebtCalc | None, Field(description="Блок «Расчёт задолженности», q13_1…q13_3.")
    ] = None
    penalty: Annotated[
        Penalty | None,
        Field(
            description="Блок «Неустойка», q14_1; q14_2 — `liability.penalty_claimed`."
        ),
    ] = None
    koap_5_35_1: Annotated[
        Koap5351 | None, Field(description="Блок «5.35.1 КоАП», q15_1…q15_3.")
    ] = None
    uk_157: Annotated[
        Uk157 | None,
        Field(
            description="Блок «157 УК», q16_2, q16_3, q16_5…q16_7; q16_1 — `liability.administrative.status` (банк v3, AG-0043; до v3 — объект `liability.administrative` с датой). q16_4 «Вынесен ли приговор» убран в банке v5 (AG-0054, D89): прежнее поле `sentenced` в старых делах игнорируется.\n"
        ),
    ] = None
    punishment_control: Annotated[
        PunishmentControl | None,
        Field(
            description="Блок «Контроль административного наказания», q17_1, q17_3; q17_2 — `liability.administrative.works_served` (`yes | no | unknown`, AG-0048).\n"
        ),
    ] = None
    tds_change: Annotated[
        TdsChange | None,
        Field(description="Блок «Изменение формы на ТДС», q18_1…q18_3."),
    ] = None
    spouse_share: Annotated[
        SpouseShare | None, Field(description="Блок «Выдел доли», q19_1…q19_5.")
    ] = None
    deal_challenge: Annotated[
        DealChallenge | None,
        Field(description="Блок «Оспаривание сделки», q20_1…q20_5."),
    ] = None
    land_plot: Annotated[
        LandPlot | None, Field(description="Блок «Земельный участок», q21_1…q21_4.")
    ] = None
    admin_claim: Annotated[
        AdminClaim | None,
        Field(description="Блок «Административный иск», q22_1…q22_3."),
    ] = None


class CaseSummary(BaseModel):
    id: UUID
    title: Annotated[
        str,
        Field(
            description="Название из плана — собирает бэкенд (architecture §7.1 — «авто»), обновляется с каждой новой версией плана. Показывается, пока нет `custom_title` (AG-0031).\n"
        ),
    ]
    custom_title: Annotated[
        str | None,
        Field(
            description="Своё название дела (`updateCase`, AG-0031); `null` — не переименовывали. Новые версии плана его не меняют. Свободный текст — человек может вписать имя должника: в модель не уходит, в логи prod не пишется. Клиент показывает `custom_title ?? title`.\n",
            max_length=60,
        ),
    ]
    status: Annotated[
        Literal["draft", "active", "archived"],
        Field(
            description="`archived` — дело завершено (AG-0031): только чтение, раздел «Завершённые» на S2, `next_action: null`. Незнакомое значение клиент показывает как `active`.\n"
        ),
    ]
    archived_at: Annotated[
        AwareDatetime | None,
        Field(
            description="Когда дело завершили — подпись «завершено D» и порядок раздела «Завершённые» (новые сверху); `null` — не завершено (AG-0031).\n"
        ),
    ]
    plan_status: Annotated[
        Literal["none", "actual", "stale"],
        Field(
            description="Состояния хаба S3: черновик без плана, план есть, план устарел.\n"
        ),
    ]
    active_turn_id: Annotated[
        UUID | None,
        Field(
            description="Ход дела в `processing`, `null` — хода нет. По нему S2/S3 показывают «идёт разбор» и возвращают на поллинг S6 после ухода с экрана (AG-0011).\n"
        ),
    ] = None
    next_action: Annotated[
        NextAction | None,
        Field(
            description="Старший повод действовать по делу — для карточки «Сейчас» на S2 (AG-0029) и главного состояния карточки дела (AG-0030). `null` — делать нечего: черновик, ожидание ответа. Пока идёт ход (`active_turn_id`), поводы от плана — `stop`, `missing_data`, `ready_to_submit`, `plan_stale` — не отдаются: план пересобирается; поводы от подач — `response_overdue`, `appeal_running` — остаются (AG-0030, Д-93). Считает сервер на дату запроса; только чтение, в `facts` нет, в модель не уходит.\n"
        ),
    ]
    digest: CaseDigest
    created_at: AwareDatetime
    updated_at: AwareDatetime


class CaseList(BaseModel):
    items: list[CaseSummary]


class AnswerValue(
    RootModel[
        str
        | float
        | list[str]
        | Period
        | MultiFollowUpAnswer
        | dict[str, str | None]
        | FollowUpAnswer1
        | FollowUpAnswer2
        | FollowUpAnswer3
        | None
    ]
):
    root: Annotated[
        str
        | float
        | list[str]
        | Period
        | MultiFollowUpAnswer
        | dict[str, str | None]
        | FollowUpAnswer1
        | FollowUpAnswer2
        | FollowUpAnswer3
        | None,
        Field(
            description="Форма зависит от `type` вопроса (architecture §7.4): `single`, `text`, `region` — строка (для `single` — `value` варианта); `multi` — массив `value`; `number` — число; `date` — дата ISO 8601; `period` — `Period`; `fields` — объект по `Question.fields[].key` со значениями `string | null`, «Не знаю» — `null` целиком; `single` с `follow_up` — `FollowUpAnswer`, «Не знаю» — `{status: unknown, period: null}` (AG-0027, D66); `single` с раскрытием `date`, `text`, `month_period` — `FollowUpAnswer` той же формы с ключом `date`, `text` или `period` (AG-0036, D74); `multi` с раскрытием `text` («Другое») — `MultiFollowUpAnswer`. У `multi` исключающий вариант (`QuestionOption.exclusive`) в массив не попадает: «Ничего из этого» — `[]`. **ПДн:** у `fields` значения — ПДн (`x-pii: true`, работодатель): бэкенд пишет их только в поле `facts` вопроса, в `situation.clarifications` — без значения, в логи и в модель не отдаёт (architecture §7.3). В `Turn.input` ответ хранится как есть — это ПДн: удаляется с делом, в логи не пишется (D90). У остальных форм ПДн нет. «Не знаю» — `unknown`, если он есть среди вариантов вопроса, иначе `null`; правило одно для всех типов, решает содержимое банка, а не клиент (AG-0014). На практике `unknown` приходит от `single`-вопросов, чьё поле `facts` знает такое значение (`debtor_profile.*`), а `multi` отвечает `null`: в массивах `facts` (`bailiff_work.problems`, `bailiff_work.documents_on_hand`) значения `unknown` нет. «Не знаю» — полноценный ответ: поле `facts` остаётся «неизвестно» (D44) и становится допущением в плане.\n"
        ),
    ]


class TurnDigest(BaseModel):
    """
    Разбор — ход с `message` и следующие за ним ходы с `answers` (раунды S7). Строка ленты и событие `turn` на S10; собирает бэкенд (D72). Текста ситуации нет.

    """

    turn_id: Annotated[
        UUID,
        Field(
            description="Последний ход разбора — по нему S6 (`processing`) и S7 (`need_info`)."
        ),
    ]
    case_id: UUID
    index: Annotated[
        int,
        Field(
            description="Номер разбора в деле с 1 — «ход N» на S10; не `Turn.index`.",
            ge=1,
        ),
    ]
    status: Annotated[
        Literal["processing", "need_info", "ready", "stop", "failed", "cancelled"],
        Field(
            description="Статус последнего хода разбора. Незнакомое значение — `unknown`."
        ),
    ]
    failure: Annotated[
        TurnFailure | None, Field(description="Только при `failed`.")
    ] = None
    gist: Annotated[
        str | None,
        Field(
            description="Суть разбора — `gist` последнего итога модели в разборе. `null` — итога нет (`processing`, `failed`, `cancelled` без итога) или суть не прошла проверку на ПДн; тогда клиент показывает название события по `first`.\n",
            max_length=80,
        ),
    ]
    first: Annotated[
        bool,
        Field(
            description="У дела нет более раннего разбора с итогом модели — «Ситуация описана», иначе «Ситуация изменилась». По ленте с курсором клиент этого не вычислит.\n"
        ),
    ]
    clarifications_count: Annotated[
        int,
        Field(
            description="Сколько вопросов S7 отвечено в разборе — «N уточнений».", ge=0
        ),
    ]
    plan_version: Annotated[
        int | None,
        Field(
            description="Версия плана, которую дал разбор (`ready`), иначе `null`.",
            ge=1,
        ),
    ]
    resumable: Annotated[
        bool,
        Field(
            description="`need_info` можно продолжить на S7: ход последний в деле и текст ещё не стёрт по TTL. Иначе — `false`, нажатие ведёт на S10. О TTL клиент не знает.\n"
        ),
    ]
    created_at: Annotated[
        AwareDatetime,
        Field(
            description="Начало разбора — время его первого хода (у разбора S5 — хода с `message`, у разбора блока — первого хода блока)."
        ),
    ]


class TurnDigestPage(BaseModel):
    items: list[TurnDigest]
    next_cursor: Annotated[
        str | None, Field(description="`null` — страниц больше нет.")
    ]


class Clarification(BaseModel):
    """
    Уточнение разбора — вопрос S7 и ответ. Текст вопроса и подписи вариантов клиент берёт из банка вопросов (`/question-bank`).

    """

    question_id: Annotated[
        str,
        Field(
            description="Id вопроса банка — `q<блок>_<номер>` по нумерации клиента (D18).",
            examples=["q5_1"],
            pattern="^q[0-9]+_[0-9]+$",
        ),
    ]
    answer: Annotated[
        str
        | float
        | list[str]
        | Period
        | MultiFollowUpAnswer
        | dict[str, str | None]
        | FollowUpAnswer1
        | FollowUpAnswer2
        | FollowUpAnswer3
        | None,
        Field(
            description="Как в `situation.clarifications`: у ответа `fields` — `null`, значение с ПДн не отдаётся (D66); у «Не знаю» — `unknown` или `null`.\n"
        ),
    ]
    assumed: Annotated[
        bool,
        Field(
            description="Ответ «Не знаю»: поле `facts` осталось неизвестным, и план строит допущение. Ставит бэкенд по исходному ответу — по `answer` у `fields` этого не отличить.\n"
        ),
    ]


class Turn1(TurnDigest):
    """
    Только при `kind: turn` — разбор с уточнениями.
    """

    clarifications: list[Clarification]


class CaseEvent(BaseModel):
    """
    Событие журнала дела S10 — ровно один блок по `kind`. Незнакомый `kind` клиент пропускает (D15).

    """

    id: str
    kind: Literal[
        "case_created",
        "turn",
        "plan_version",
        "submission",
        "response",
        "document_prepared",
    ]
    at: AwareDatetime
    turn: Annotated[
        Turn1 | None,
        Field(description="Только при `kind: turn` — разбор с уточнениями."),
    ] = None
    plan_version: Annotated[
        PlanVersion | None, Field(description="Только при `kind: plan_version`.")
    ] = None
    submission: Annotated[
        Submission | None,
        Field(
            description="Только при `kind: submission` — подачи одного дня и одного канала одним событием, выводится при чтении из `facts.submissions` (D90). Нажатие — «Мои подачи».\n"
        ),
    ] = None
    response: Annotated[
        Response | None,
        Field(
            description="Только при `kind: response` — ответ пристава по подаче. Нажатие — «Мои подачи»."
        ),
    ] = None
    document_prepared: Annotated[
        DocumentPrepared | None,
        Field(
            description="Только при `kind: document_prepared` — пользователь скачал документы или поделился ими (`markDocumentsPrepared`, К-5). Один документ — «Подготовлен документ «…»», нажатие — S9 документа (нет в текущем плане — S9 «из каталога»); больше одного — «Подготовлены документы (N шт.)», нажатие — S8. Скачал или поделился — в событии нет: подписи у строки нет.\n"
        ),
    ] = None


class CaseEventPage(BaseModel):
    items: list[CaseEvent]
    next_cursor: Annotated[
        str | None, Field(description="`null` — страниц больше нет.")
    ]


class Catalog(BaseModel):
    version: Annotated[str, Field(examples=["v1"])]
    items: list[CatalogItem]
    groups: Annotated[
        list[CatalogGroup],
        Field(
            description="Разделы каталога клиента 🔒 в его порядке (AG-0020). Для S4.5a: заголовок группы и её документы. Капс заголовка — стиль экрана, не данные.\n"
        ),
    ]


class QuestionBlock(BaseModel):
    """
    Спецблок банка (AG-0036, D74). `instructions` и `notes` — AG-0047, D82, банк v4: необязательные, нет ключа — пусто.

    """

    id: Annotated[
        str,
        Field(
            description="Id спецблока — `QuestionBank.blocks[].id`, латиница `snake_case` (AG-0036, D74). Незнакомый клиенту id (банк в кэше старше плана) — блок не показывается.\n",
            examples=["koap_5_35_1"],
            pattern="^[a-z][a-z0-9_]*$",
        ),
    ]
    title: Annotated[
        str,
        Field(
            description="Название блока — строка списка на S8, метка шага, шапка S7 «{title} · вопросы».",
            examples=["5.35.1 КоАП"],
        ),
    ]
    hint: Annotated[
        str,
        Field(
            description="Пояснение строки «не начат» — наш текст, ⏳ Q72.",
            examples=["Привлечь должника к административной ответственности"],
        ),
    ]
    order: Annotated[
        int,
        Field(
            description="Порядок блоков у клиента; на S8 строки сортируются по состоянию, затем по `order`.",
            ge=1,
        ),
    ]
    closed_reasons: Annotated[
        list[ClosedReason],
        Field(
            description="Причины закрытия блока — коды для `Plan.blocks[].reason_code` и текст строки «закрыт» на S8. Текст — клиента 🔒 (без «Блок закрыт»).\n"
        ),
    ]
    checklists: Annotated[
        list[Checklist],
        Field(
            description="Чек-листы шагов блока — `PlanStep.checklist_id`; пункты — клиента 🔒."
        ),
    ]
    instructions: Annotated[
        list[BlockInstruction] | None,
        Field(
            description="Инструкции клиента для шагов — `PlanStep.howto_id` (AG-0047, D82). Тексты версионируются вместе с банком, модель выбирает только id. Нет ключа — пусто: старый кэш.\n"
        ),
    ] = None
    notes: Annotated[
        list[BlockNote] | None,
        Field(
            description="Фиксированные плашки шага — `PlanStep.warnings[].code` (AG-0047, D82): заголовок, текст и тон — из банка, текст модели у такого кода не показывается. Три кода читает только приложение — в `warnings[]` модель их не ставит, валидатор отбрасывает (AG-0054, D89): `submit_hint` — подсказка о подаче в разделе блока на S8 вместо общей подсказки ОСП, `not_expired_yet` — плашка шага с `not_before`, дата которого не прошла, `overdue_motion` — пояснение к прошедшему сроку шага с `overdue_documents`. Нет ключа — пусто.\n"
        ),
    ] = None


class PlanContent(BaseModel):
    """
    План в том виде, в каком его возвращает модель, после валидации (architecture §7.7). Свободный текст модели — только `summary`, `steps[].title`, `steps[].body`, `steps[].alternatives[].title` и `.body`, `assumptions[]`, `warnings[].text` и `steps[].warnings[].text` (D6, D74).

    """

    algorithm: Annotated[
        Literal[
            "base",
            "not_opened",
            "closed_with_debt",
            "hidden_income",
            "search",
            "reopen",
            "no_action",
        ],
        Field(
            description="`no_action` — «Действий не требуется»: план дела закрыт целиком («Окончено» → «Фактическое исполнение»), это не `stop` (AG-0036, D74). `no_action` ⇔ `steps: []` — проверяет валидатор; суть — в `summary`, S8 показывает её без шагов с «Ситуация изменилась». Обычная версия плана, видна в S10.\n"
        ),
    ]
    summary: str
    assumptions: Annotated[
        list[str],
        Field(description="Допущения модели; у каждого на S8 — «это не так» → S5."),
    ]
    warnings: list[PlanWarning]
    steps: list[PlanStep]
    documents: Annotated[
        list[PlanDocument],
        Field(
            description="Дедуплицированный список для экрана документов; привязка к шагам — `steps[].documents` и `steps[].alternatives[].documents`.\n"
        ),
    ]
    blocks: Annotated[
        list[PlanBlock] | None,
        Field(
            description="Спецблоки, которых коснулся план (AG-0036, D74): `in_plan` — у блока есть шаги (`steps[].block_id`), `closed` — блок закрыт по ответам, шагов у него нет. Блока банка здесь нет — «не начат». Каждый `block_id` — не больше одного раза. Нет ключа — пусто: старые версии плана. Список целиком — в каждой версии: блок, которого не коснулся ход, бэкенд переносит из прошлой версии (D90 п. 22).\n"
        ),
    ] = None


class Clarification1(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    question_id: Annotated[
        str,
        Field(
            description="Id вопроса банка — `q<блок>_<номер>` по нумерации клиента (D18).",
            examples=["q5_1"],
            pattern="^q[0-9]+_[0-9]+$",
        ),
    ]
    answer: Annotated[
        str
        | float
        | list[str]
        | Period
        | MultiFollowUpAnswer
        | dict[str, str | None]
        | FollowUpAnswer1
        | FollowUpAnswer2
        | FollowUpAnswer3
        | None,
        Field(
            description="Форма зависит от `type` вопроса (architecture §7.4): `single`, `text`, `region` — строка (для `single` — `value` варианта); `multi` — массив `value`; `number` — число; `date` — дата ISO 8601; `period` — `Period`; `fields` — объект по `Question.fields[].key` со значениями `string | null`, «Не знаю» — `null` целиком; `single` с `follow_up` — `FollowUpAnswer`, «Не знаю» — `{status: unknown, period: null}` (AG-0027, D66); `single` с раскрытием `date`, `text`, `month_period` — `FollowUpAnswer` той же формы с ключом `date`, `text` или `period` (AG-0036, D74); `multi` с раскрытием `text` («Другое») — `MultiFollowUpAnswer`. У `multi` исключающий вариант (`QuestionOption.exclusive`) в массив не попадает: «Ничего из этого» — `[]`. **ПДн:** у `fields` значения — ПДн (`x-pii: true`, работодатель): бэкенд пишет их только в поле `facts` вопроса, в `situation.clarifications` — без значения, в логи и в модель не отдаёт (architecture §7.3). В `Turn.input` ответ хранится как есть — это ПДн: удаляется с делом, в логи не пишется (D90). У остальных форм ПДн нет. «Не знаю» — `unknown`, если он есть среди вариантов вопроса, иначе `null`; правило одно для всех типов, решает содержимое банка, а не клиент (AG-0014). На практике `unknown` приходит от `single`-вопросов, чьё поле `facts` знает такое значение (`debtor_profile.*`), а `multi` отвечает `null`: в массивах `facts` (`bailiff_work.problems`, `bailiff_work.documents_on_hand`) значения `unknown` нет. «Не знаю» — полноценный ответ: поле `facts` остаётся «неизвестно» (D44) и становится допущением в плане.\n"
        ),
    ]


class Situation(BaseModel):
    """
    Текста ситуации здесь нет (AG-0033, D72): исходный текст не храним — он живёт в `Turn.input.message` до итога разбора или TTL. Остались только уточнения.

    """

    model_config = ConfigDict(
        extra="forbid",
    )
    clarifications: Annotated[
        list[Clarification1] | None,
        Field(
            description="Ответы на уточняющие вопросы — их пишет ход с `answers`, клиент не правит. Ответ на вопрос типа `text` (q7_1) — свободный текст с ПДн: `answer` — `x-pii: true`, в модель уходит только маскированным (D93). Ответ `fields` (ПДн, AG-0027) пишется без значения — `answer: null`, значение живёт только в поле `facts` вопроса. Валидатор отбрасывает вопрос, чей `question_id` здесь уже есть (architecture §7.7).\n"
        ),
    ] = None


class Facts(BaseModel):
    """
    Состояние дела (D5). `null` — «неизвестно»: «не знаю», не заполнено на пройденном шаге анкеты или не применимо (`share` при `kind: fixed`, D47) — сигнал модели, что здесь можно спросить. Отсутствие ключа — «не заполнял»: поля никто не касался, и `PATCH` его не трогает (RFC 7396, D44). `null` хранится, а не снимает ключ (D91 п. 4); его допускают поля вне элементов массивов, кроме служебных, поля элементов массивов — нет (D101). Незнакомый ключ — ошибка схемы (D91 п. 7). Массивы — пустые, если ничего не известно. Поля с `x-pii: true` в модель не уходят (D7); что уходит вместо них — architecture §7.3.

    """

    model_config = ConfigDict(
        extra="forbid",
    )
    schema_version: Literal[1]
    creditor: Annotated[
        Creditor | None,
        Field(
            description="Взыскатель — шапка любого документа. Паспорт, СНИЛС, ИНН и банковские реквизиты нужны только `req_open_enforcement`; хранить ли их — ⏳ Q9.\n"
        ),
    ] = None
    debtor: Debtor | None = None
    children: Annotated[
        list[Child] | None,
        Field(
            description="В модель уходят количество, возрасты и все ли дети несовершеннолетние."
        ),
    ] = None
    writ: Annotated[Writ | None, Field(description="Исполнительный документ.")] = None
    alimony: Alimony | None = None
    enforcement: Annotated[
        Enforcement | None,
        Field(
            description="Исполнительное производство. Состав полей зависит от `status` — его спрашивает первый шаг анкеты (AG-0034, D73): `active` — номер, даты, пристав, ОСП; `closed` — то же с `closed_at` и вопросами окончания (`closed_reason`, `writ_lost`, `closing_order_on_hand`); `not_opened` — «Подача листа». Поля чужой ветки на пройденном шаге уходят `null` (D47). Маршрут `not_opened` — по `writ_sent`, его спрашивает тот же шаг 1 (AG-0048, D84): `true` — только `writ_channel` и `writ_received_at`, стороны, ИД и ОСП анкета не спрашивает и не пишет (`region`, `osp`, `osp_head_name` — `null`); `false` и без ответа — стороны, ИД, ОСП с начальником и `debtor_profile.known_info`. Долг (`debt`) в `not_opened` не спрашивается и анкетой не пишется — ключа нет, прежнее значение остаётся.\n"
        ),
    ] = None
    debt: Debt | None = None
    liability: Liability | None = None
    property: Annotated[
        list[PropertyItem] | None,
        Field(description="Имущество должника; ПДн — поля `details` и `address`."),
    ] = None
    debtor_profile: DebtorProfile | None = None
    payments: Payments | None = None
    bailiff_work: BailiffWork | None = None
    submissions: Annotated[
        list[Submission1] | None,
        Field(
            description="Что уже подавалось (S4.5). `elapsed_working_days` по каждой подаче считает код (D13), в фактах его нет; сроки и состояния подач — `Case.submission_tracks` (AG-0023).\n"
        ),
    ] = None
    blocks: Annotated[
        Blocks | None,
        Field(
            description="Ответы на вопросы спецблоков (AG-0036, D74) — ветка на блок, ключ — `QuestionBank.blocks[].id`. Пишет ход (`answers` или `block_id`) по `field` вопроса; анкета их не касается, модель ядра их не разбирает. Вопросы, совпавшие с анкетой по тексту и вариантам, пишут в прежние поля (`debtor_profile.wanted`, `debtor_profile.hiding_signs`, `liability.administrative.status`, `liability.administrative.works_served`, `liability.penalty_claimed`), здесь их нет. Значения enum — предложение фронта, подписи — клиента 🔒. ПДн — только свободный текст `debt_calc.errors` (D93).\n"
        ),
    ] = None
    situation: Annotated[
        Situation | None,
        Field(
            description="Текста ситуации здесь нет (AG-0033, D72): исходный текст не храним — он живёт в `Turn.input.message` до итога разбора или TTL. Остались только уточнения.\n"
        ),
    ] = None


class PlanContentRef(RootModel[PlanContent]):
    root: PlanContent


class Answer(BaseModel):
    question_id: Annotated[
        str,
        Field(
            description="Id вопроса банка — `q<блок>_<номер>` по нумерации клиента (D18).",
            examples=["q5_1"],
            pattern="^q[0-9]+_[0-9]+$",
        ),
    ]
    value: Annotated[
        str
        | float
        | list[str]
        | Period
        | MultiFollowUpAnswer
        | dict[str, str | None]
        | FollowUpAnswer1
        | FollowUpAnswer2
        | FollowUpAnswer3
        | None,
        Field(
            description="Форма зависит от `type` вопроса (architecture §7.4): `single`, `text`, `region` — строка (для `single` — `value` варианта); `multi` — массив `value`; `number` — число; `date` — дата ISO 8601; `period` — `Period`; `fields` — объект по `Question.fields[].key` со значениями `string | null`, «Не знаю» — `null` целиком; `single` с `follow_up` — `FollowUpAnswer`, «Не знаю» — `{status: unknown, period: null}` (AG-0027, D66); `single` с раскрытием `date`, `text`, `month_period` — `FollowUpAnswer` той же формы с ключом `date`, `text` или `period` (AG-0036, D74); `multi` с раскрытием `text` («Другое») — `MultiFollowUpAnswer`. У `multi` исключающий вариант (`QuestionOption.exclusive`) в массив не попадает: «Ничего из этого» — `[]`. **ПДн:** у `fields` значения — ПДн (`x-pii: true`, работодатель): бэкенд пишет их только в поле `facts` вопроса, в `situation.clarifications` — без значения, в логи и в модель не отдаёт (architecture §7.3). В `Turn.input` ответ хранится как есть — это ПДн: удаляется с делом, в логи не пишется (D90). У остальных форм ПДн нет. «Не знаю» — `unknown`, если он есть среди вариантов вопроса, иначе `null`; правило одно для всех типов, решает содержимое банка, а не клиент (AG-0014). На практике `unknown` приходит от `single`-вопросов, чьё поле `facts` знает такое значение (`debtor_profile.*`), а `multi` отвечает `null`: в массивах `facts` (`bailiff_work.problems`, `bailiff_work.documents_on_hand`) значения `unknown` нет. «Не знаю» — полноценный ответ: поле `facts` остаётся «неизвестно» (D44) и становится допущением в плане.\n"
        ),
    ]


class Plan(BaseModel):
    """
    Сохранённая версия плана — `PlanContent` плюс поля бэкенда (D14).
    """

    id: UUID
    case_id: UUID
    turn_id: UUID
    version: Annotated[int, Field(ge=1)]
    stale: Annotated[
        bool, Field(description="`facts` менялись после генерации (architecture §7.1).")
    ]
    created_at: AwareDatetime
    missing_fields: Annotated[
        dict[str, list[str]],
        Field(
            description="Недостающие обязательные поля шаблона по документам плана — пути в `facts` (architecture §7.7 п. 3). Считает бэкенд, не модель, при каждом чтении плана по текущим `facts`; поля `transient: true` (реквизиты взыскателя, вводятся при рендере) сюда не входят (D90). Документа нет в объекте или список пуст — данных хватает.\n",
            examples=[
                {"req_open_enforcement": ["creditor.passport", "creditor.snils"]}
            ],
        ),
    ]


class QuestionBank(BaseModel):
    version: Annotated[str, Field(examples=["v2"])]
    questions: list[Question]
    blocks: Annotated[
        list[QuestionBlock] | None,
        Field(
            description="Справочник спецблоков (AG-0036, D74) — список «Что ещё можно сделать» на S8 и шапка S7 блока. Версия и кэш — общие с банком, отдельного эндпоинта нет. Нет ключа — пусто: старый кэш.\n"
        ),
    ] = None


class ModelReadyResult(BaseModel):
    status: Literal["ready"]
    gist: Annotated[
        str | None,
        Field(
            description="Суть хода без имён, ≤ 80 символов — строка ленты и S10 (AG-0033, D72). Свободный текст модели (запрет 3): в .docx не попадает. Проверку на ПДн делает бэкенд; не прошла — `null`, повторно модель не зовём. По правилу имён нет, но гарантии нет (проверка — D93) — в модель и prod-логи не уходит.\n",
            max_length=80,
        ),
    ]
    plan: PlanContent


class FactsRef(RootModel[Facts]):
    root: Facts


class Case(CaseSummary):
    facts: FactsRef
    last_turn: Annotated[
        LastTurn | None,
        Field(
            description="Последний законченный ход дела; `null` — ходов ещё не было. Идущий ход — в `active_turn_id`, не здесь. По нему S3 узнаёт о `stop`, когда `next_action` занят более срочным поводом (жалоба), и открывает S8 stop (AG-0029, ревью). Только чтение, в `facts` нет, в модель не уходит.\n"
        ),
    ]
    submission_tracks: Annotated[
        list[SubmissionTrack],
        Field(
            description="Сроки по подачам — считает сервер на дату запроса, по одному элементу на каждую `facts.submissions[]` (AG-0023, ответ клиента 21); у завершённого дела (`status: archived`) — на дату `archived_at`, сроки не идут (AG-0031). Только чтение, в `facts` нет, в модель не уходит. S8 (строка «Мои подачи», «Ответ до»), S9-submitted и «Мои подачи» берут сроки отсюда; клиент сам считает только подпись формы до сохранения (D62).\n"
        ),
    ]


class ReadyResult(BaseModel):
    status: Literal["ready"]
    gist: Annotated[
        str | None,
        Field(
            description="Суть хода без имён, ≤ 80 символов — строка ленты и S10 (AG-0033, D72). Свободный текст модели (запрет 3): в .docx не попадает. Проверку на ПДн делает бэкенд; не прошла — `null`, повторно модель не зовём. По правилу имён нет, но гарантии нет (проверка — D93) — в модель и prod-логи не уходит.\n",
            max_length=80,
        ),
    ]
    plan: Plan


class TurnResult(RootModel[NeedInfoResult | ReadyResult | StopResult]):
    root: Annotated[
        NeedInfoResult | ReadyResult | StopResult,
        Field(
            description="Итог хода — ровно один из трёх вариантов (architecture §7.5).",
            discriminator="status",
        ),
    ]


class Turn(BaseModel):
    id: UUID
    case_id: UUID
    index: Annotated[int, Field(ge=1)]
    input: Annotated[
        TurnRequest | Input,
        Field(
            description="Ввод хода как в `TurnRequest`, но `message` после итога разбора (`ready`, `stop`) или TTL — `null`: текст стёрт (AG-0033, D72). Пока текст жив — для раундов S7, повтора с фидбеком валидатора и «Повторить» на S6.\n"
        ),
    ]
    status: Annotated[
        Literal["processing", "need_info", "ready", "stop", "failed", "cancelled"],
        Field(description="`cancelled` — отменён клиентом (`POST …/cancel`, AG-0011)."),
    ]
    stage: Annotated[
        Literal["received", "analyzing", "validating"] | None,
        Field(
            description="Только при `processing`: этап хода на бэкенде — по нему S6 меняет текст стадии (AG-0011). `received` — принят, `analyzing` — ждём модель, `validating` — проверка ответа валидатором. Набор этапов подтверждает бэкенд.\n"
        ),
    ] = None
    result: Annotated[
        NeedInfoResult | ReadyResult | StopResult | None,
        Field(
            description="Только при `need_info`, `ready` и `stop`; в остальных статусах поля нет.",
            discriminator="status",
        ),
    ] = None
    failure: Annotated[
        TurnFailure | None,
        Field(description="Только при `failed`; в остальных статусах поля нет."),
    ] = None
    created_at: AwareDatetime
    completed_at: AwareDatetime | None = None


class Schema(BaseModel):
    """
    Ввод хода — ровно одно из трёх. `message` — ситуация своими словами; `answers` — ответы на вопросы последнего `need_info`, не больше 4 (D8); `block_id` + `answers` — ход спецблока, от 0 до 6 ответов на вопросы этого блока (AG-0036, D74).

    """

    model_config = ConfigDict(
        extra="forbid",
    )
    message: Annotated[
        str,
        Field(
            description="Ситуация своими словами — свободный текст с ПДн: в модель уходит маскированным (D93). В `facts` не пишется: живёт в `Turn.input` до итога разбора или TTL (D72). Поле S5 — не больше 2000 символов и не меньше 40 без пробелов по краям; запас до 2200 — строки отмеченных чипсов, которые клиент дописывает нумерованным списком (D49).\n",
            max_length=2200,
            min_length=40,
        ),
    ]


class SchemaModel(BaseModel):
    """
    Ввод хода — ровно одно из трёх. `message` — ситуация своими словами; `answers` — ответы на вопросы последнего `need_info`, не больше 4 (D8); `block_id` + `answers` — ход спецблока, от 0 до 6 ответов на вопросы этого блока (AG-0036, D74).

    """

    model_config = ConfigDict(
        extra="forbid",
    )
    answers: Annotated[list[Answer], Field(max_length=4, min_length=1)]


class SchemaModel1(BaseModel):
    """
    Ввод хода — ровно одно из трёх. `message` — ситуация своими словами; `answers` — ответы на вопросы последнего `need_info`, не больше 4 (D8); `block_id` + `answers` — ход спецблока, от 0 до 6 ответов на вопросы этого блока (AG-0036, D74).

    """

    model_config = ConfigDict(
        extra="forbid",
    )
    block_id: Annotated[
        str,
        Field(
            description="Id спецблока — `QuestionBank.blocks[].id`, латиница `snake_case` (AG-0036, D74). Незнакомый клиенту id (банк в кэше старше плана) — блок не показывается.\n",
            examples=["koap_5_35_1"],
            pattern="^[a-z][a-z0-9_]*$",
        ),
    ]
    answers: Annotated[
        list[Answer],
        Field(
            description="Ответы только на вопросы блока (`Question.block` = `block_id`), не отвеченные в `facts`: отвечен — только значением поля из `options[].value` этого вопроса (у объекта — `status`, у массива — каждый элемент), иначе задаётся и ответ перезаписывает поле (architecture §7.4). Вопрос, скрытый условием `show_if`, не отвечается; `show_if` — по ответу этого хода, для отброшенного целевого вопроса — по `facts`. Ход по кнопке шага (`PlanStep.ask`, AG-0054, D89) — вопросы набора и зависимые от них по `show_if`, в том числе отвеченные в `facts`; вопросы набора, скрытые `show_if`, уходят `null` — стирают прежний ответ (смена ответа в опроснике). Пусто — всё отвечено. Шесть — предел: опросник «Ареста» — ровно шесть (D74, D89).\n",
            max_length=6,
            min_length=0,
        ),
    ]


class SchemaModel2(RootModel[Schema | SchemaModel | SchemaModel1]):
    root: Annotated[
        Schema | SchemaModel | SchemaModel1,
        Field(
            description="Ввод хода — ровно одно из трёх. `message` — ситуация своими словами; `answers` — ответы на вопросы последнего `need_info`, не больше 4 (D8); `block_id` + `answers` — ход спецблока, от 0 до 6 ответов на вопросы этого блока (AG-0036, D74).\n",
            title="TurnRequest",
        ),
    ]


class TurnRequest(RootModel[Schema | SchemaModel | SchemaModel1]):
    root: Annotated[
        Schema | SchemaModel | SchemaModel1,
        Field(
            description="Ввод хода — ровно одно из трёх. `message` — ситуация своими словами; `answers` — ответы на вопросы последнего `need_info`, не больше 4 (D8); `block_id` + `answers` — ход спецблока, от 0 до 6 ответов на вопросы этого блока (AG-0036, D74).\n",
            title="TurnRequest",
        ),
    ]


class Schema_1(RootModel[NeedInfoResult | ModelReadyResult | StopResult]):
    root: Annotated[
        NeedInfoResult | ModelReadyResult | StopResult,
        Field(
            description="Итог хода в форме ответа модели — ровно один из трёх вариантов (architecture §7.5). Схема `response_format` и `TurnValidator`; итог хода в HTTP API — `TurnResult` в docs/api/openapi.yaml, у `ready` там `Plan` (D88).",
            discriminator="status",
            title="ModelTurnResult",
        ),
    ]


class ModelTurnResult(RootModel[NeedInfoResult | ModelReadyResult | StopResult]):
    root: Annotated[
        NeedInfoResult | ModelReadyResult | StopResult,
        Field(
            description="Итог хода в форме ответа модели — ровно один из трёх вариантов (architecture §7.5). Схема `response_format` и `TurnValidator`; итог хода в HTTP API — `TurnResult` в docs/api/openapi.yaml, у `ready` там `Plan` (D88).",
            discriminator="status",
            title="ModelTurnResult",
        ),
    ]
