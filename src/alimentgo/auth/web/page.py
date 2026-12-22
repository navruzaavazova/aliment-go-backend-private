# ruff: noqa: E501 — разметка и CSS макета дословно
"""Страница нового пароля — разметка, CSS и скрипт из `.workflow/tasks/AG-0061/docs/reset-page.html`, строки — texts.md §3
(версия 1) дословно. Своих строк здесь нет; «наш текст» — черновик (⏳ Q124).

Перенесено из макета: CSS до блока «Обвязка макета» и разметка внутри `.viewport`; `.frame` заменён на `body`,
у `.viewport` — `min-height:100vh`. Скрипт — без блока «только макет»; ошибку, которую показал сервер, он при загрузке
не стирает. Стили и скрипт — инлайн с `nonce` (CSP без `unsafe-inline`), внешних ресурсов нет. Без JS страница работает:
правила проверяет сервер. Пароль в HTML не возвращается.
"""

import html
from dataclasses import dataclass

# --- Тексты (texts.md §3) ------------------------------------------------------------------------------------------
PAGE_BRAND = "AlimentGo"  # page.brand
PAGE_BRAND_CAPTION = "Взыскание алиментов"  # page.brand_caption
# Форма
PAGE_FORM_TITLE_TAG = "Новый пароль · AlimentGo"  # page.form.title_tag
PAGE_FORM_TITLE = "Новый пароль"  # page.form.title
PAGE_FORM_SUBTITLE = "Для аккаунта {email}"  # page.form.subtitle
PAGE_FORM_LABEL = "Пароль"  # page.form.label
PAGE_FORM_SHOW = "Показать"  # page.form.show
PAGE_FORM_SHOW_A11Y = "Показать пароль"  # page.form.show_a11y
PAGE_FORM_RULES_A11Y = "Правила пароля"  # page.form.rules_a11y
PAGE_FORM_RULE_LENGTH = "От 8 символов"  # page.form.rule_length
PAGE_FORM_RULE_DIGIT = "Есть цифра"  # page.form.rule_digit
PAGE_FORM_RULE_CAPITAL = "Желательно — заглавная"  # page.form.rule_capital
PAGE_FORM_RULE_NOT_MET_A11Y = ", не выполнено"  # page.form.rule_not_met_a11y (met и hide — в скрипте)
PAGE_FORM_SUBMIT = "Сохранить пароль"  # page.form.submit
PAGE_FORM_ERROR_TOO_LONG = "Пароль длиннее 128 символов. Сократите его"  # page.form.error_too_long
PAGE_FORM_ERROR_TOO_SHORT = "Пароль короче 8 символов. Дополните его"  # page.form.error_too_short
PAGE_FORM_ERROR_NO_DIGIT = "В пароле нет цифры. Добавьте хотя бы одну"  # page.form.error_no_digit
PAGE_FORM_ERROR_SERVER = "Не удалось сохранить пароль. Попробуйте ещё раз"  # page.form.error_server
# Готово
PAGE_DONE_TITLE_TAG = "Пароль изменён · AlimentGo"  # page.done.title_tag
PAGE_DONE_TITLE = "Пароль изменён"  # page.done.title
PAGE_DONE_TEXT = "Вернитесь в приложение AlimentGo и войдите с новым паролем."  # page.done.text
PAGE_DONE_SESSIONS = "На устройствах, где вы уже вошли, вход сохранится."  # page.done.sessions
PAGE_DONE_CLOSE = "Эту страницу можно закрыть."  # page.done.close
# Ссылка устарела или уже использована
PAGE_EXPIRED_TITLE_TAG = "Ссылка не действует · AlimentGo"  # page.expired.title_tag
PAGE_EXPIRED_TITLE = "Ссылка больше не действует"  # page.expired.title
PAGE_EXPIRED_TEXT = "Ссылка действует час и открывается один раз."  # page.expired.text
PAGE_EXPIRED_ACTION = "Запросите новую в приложении AlimentGo: «Забыли пароль?» на экране входа."  # page.expired.action
# Страница не открылась
PAGE_ERROR_TITLE_TAG = "Страница не открылась · AlimentGo"  # page.error.title_tag
PAGE_ERROR_TITLE = "Страница не открылась"  # page.error.title
PAGE_ERROR_TEXT = "Сервер не ответил. Попробуйте ещё раз через минуту."  # page.error.text
PAGE_ERROR_RETRY = "Попробовать ещё раз"  # page.error.retry

# --- CSS макета (строки 11–119 reset-page.html) --------------------------------------------------------------------
_CSS = r"""/* ===== Токены — docs/design/tokens.json приложения, светлая тема. Имена — как в tokens.css (--olz-*). ===== */
:root{
  --olz-primary:#3F6BD8;
  --olz-accent-text:#2C55B8;
  --olz-primary-disabled:#CBD8F6;
  --olz-on-primary:#FFFFFF;
  --olz-on-primary-disabled:#4E6394;
  --olz-background:#F7F7F5;
  --olz-container-low:#FFFFFF;
  --olz-container-high:#E9E6E1;
  --olz-glass:rgba(255,255,255,.82);
  --olz-outline:rgba(28,27,26,.12);
  --olz-outline-variant:rgba(28,27,26,.06);
  --olz-on-surface:#1C1B1A;
  --olz-on-surface-variant:#54575D;
  --olz-on-surface-muted:#6B6E75;
  --olz-success:#177A33;
  --olz-error:#C5221F;
  --olz-tint-success:rgba(23,122,51,.08);
  --olz-border-success:rgba(23,122,51,.22);
  --olz-tint-error:rgba(197,34,31,.08);
  --olz-border-error:rgba(197,34,31,.22);
  --olz-glow-primary:0 0 24px rgba(63,107,216,.4);
  --olz-focus-glow:0 0 20px rgba(63,107,216,.11);
  --olz-radius-card:20px;
  --olz-radius-field:16px;
  --olz-radius-pill:100px;
  --olz-screen-padding:20px;
  --olz-grid-gap:12px;
  --olz-min-touch:48px;
  /* Шрифты: Manrope и Inter не подключаются (без внешних зависимостей), дальше — системные. */
  --font-text:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif;
  --font-display:Manrope,Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif;
}

/* ===== Страница (переносится в серверный шаблон) ===== */
.viewport{container:page / inline-size;min-height:100%;background:var(--olz-background);color:var(--olz-on-surface);font:400 15px/1.55 var(--font-text);-webkit-text-size-adjust:100%}
.viewport *,.viewport *::before,.viewport *::after{box-sizing:border-box}
.pg{max-width:440px;margin:0 auto;padding:24px var(--olz-screen-padding) 40px;display:flex;flex-direction:column;gap:28px}
.pg-brand{margin:0}
.pg-mark{margin:0;font:800 20px/1 var(--font-display);letter-spacing:.16em;color:var(--olz-on-surface)}
.pg-cap{margin:6px 0 0;font:500 12px/1 var(--font-text);letter-spacing:.16em;text-transform:uppercase;color:var(--olz-on-surface-muted)}
.pg-main{display:flex;flex-direction:column;gap:var(--olz-grid-gap)}
.pg-title{margin:0;font:700 21px/1.25 var(--font-display);letter-spacing:-.2px}
.pg-sub{margin:-6px 0 8px;font:400 13px/1.45 var(--font-text);color:var(--olz-on-surface-variant)}
.pg-email{font-weight:600;color:var(--olz-on-surface);overflow-wrap:anywhere}
.pg-form{display:flex;flex-direction:column;gap:var(--olz-grid-gap);margin:0}

/* Поле — AppTextField + FieldDecoration */
.fld-label{display:block;margin:0 0 6px;font:400 12px/1.4 var(--font-text);color:var(--olz-on-surface-muted)}
.fld-box{display:flex;align-items:stretch;height:56px;background:var(--olz-container-low);border:1px solid var(--olz-outline);border-radius:var(--olz-radius-field);transition:box-shadow 160ms cubic-bezier(.2,0,0,1),border-color 160ms cubic-bezier(.2,0,0,1)}
.fld-box:focus-within{border-color:var(--olz-primary);box-shadow:inset 0 0 0 1px var(--olz-primary),var(--olz-focus-glow)}
.fld-input{flex:1;min-width:0;height:100%;margin:0;padding:0 16px;border:0;background:transparent;color:var(--olz-on-surface);font:400 16px/1.35 var(--font-text);outline:none;border-radius:var(--olz-radius-field)}
.fld-input:disabled{color:var(--olz-on-surface-muted)}
.fld-toggle{flex:none;min-width:var(--olz-min-touch);padding:0 16px;margin:0;border:0;background:none;color:var(--olz-accent-text);font:600 13px/1 var(--font-text);cursor:pointer;border-radius:0 var(--olz-radius-field) var(--olz-radius-field) 0}
.fld-toggle:focus-visible{outline:2px solid var(--olz-accent-text);outline-offset:-4px}
.fld-toggle:disabled{color:var(--olz-on-surface-muted);cursor:default}
.fld-err{margin:6px 0 0;font:400 12px/1.4 var(--font-text);color:var(--olz-error)}
.fld--error .fld-box{background:var(--olz-tint-error);border-color:var(--olz-error);box-shadow:inset 0 0 0 1px var(--olz-error)}

/* Правила — RuleChips: пилюли 24, красных нет */
.rules{display:flex;flex-wrap:wrap;gap:6px;margin:-4px 0 0;padding:0;list-style:none}
.pill{display:inline-flex;align-items:center;gap:5px;height:24px;padding:0 9px;border:1px solid transparent;border-radius:var(--olz-radius-pill);background:var(--olz-container-high);color:var(--olz-on-surface-variant);font:600 12px/1 var(--font-text);text-transform:uppercase;white-space:nowrap}
.pill-ic{display:none;width:13px;height:13px;fill:currentColor}
.pill.is-met .pill-ic{display:inline-block}
.pill--req.is-met{background:var(--olz-tint-success);border-color:var(--olz-border-success);color:var(--olz-success)}

/* Кнопка — AppButton primaryGlow lg54 */
.btn{position:relative;display:flex;align-items:center;justify-content:center;width:100%;height:54px;margin:8px 0 0;padding:0 24px;border:0;border-radius:var(--olz-radius-pill);background:var(--olz-primary);color:var(--olz-on-primary);box-shadow:var(--olz-glow-primary);font:600 16px/1 var(--font-text);text-decoration:none;cursor:pointer;transition:filter 160ms cubic-bezier(.2,0,0,1)}
.btn:hover{filter:brightness(.95)}
.btn:focus-visible{outline:2px solid var(--olz-accent-text);outline-offset:3px}
.btn:disabled{background:var(--olz-primary-disabled);color:var(--olz-on-primary-disabled);box-shadow:none;cursor:default;filter:none}
.btn[aria-busy="true"]{background:var(--olz-primary);box-shadow:var(--olz-glow-primary)}
.btn[aria-busy="true"] .btn-label{visibility:hidden}
.btn-spin{display:none;position:absolute;width:20px;height:20px;border:2.5px solid rgba(255,255,255,.35);border-top-color:var(--olz-on-primary);border-radius:50%;animation:spin 800ms linear infinite}
.btn[aria-busy="true"] .btn-spin{display:block}
@keyframes spin{to{transform:rotate(360deg)}}

/* Плашка ошибки — InfoBanner, тон deadEnd */
.banner{display:flex;align-items:flex-start;gap:10px;margin:0;padding:12px 14px;border:1px solid var(--olz-border-error);border-radius:var(--olz-radius-field);background:var(--olz-tint-error);font:400 14px/1.4 var(--font-text);color:var(--olz-on-surface)}
.banner svg{flex:none;width:20px;height:20px;fill:var(--olz-error)}
.banner p{margin:0}

/* Состояния-итоги — центрированный экран, как S1.4 */
.pg-main--center{align-items:center;text-align:center;gap:14px;padding-top:24px}
.ic{display:grid;place-items:center;width:76px;height:76px;border-radius:50%;border:1px solid}
.ic svg{width:36px;height:36px}
.ic--ok{background:var(--olz-tint-success);border-color:var(--olz-border-success)}
.ic--ok svg{fill:var(--olz-success)}
.ic--err{background:var(--olz-tint-error);border-color:var(--olz-border-error)}
.ic--err svg{fill:var(--olz-error)}
.pg-display{margin:4px 0 0;font:800 30px/1.15 var(--font-display);letter-spacing:-.4px}
.pg-text{margin:0;font:400 15px/1.55 var(--font-text);color:var(--olz-on-surface)}
.pg-text--sec{font:400 13px/1.45 var(--font-text);color:var(--olz-on-surface-variant)}
.pg-caption{margin:8px 0 0;font:400 12px/1.4 var(--font-text);color:var(--olz-on-surface-muted)}
.pg-main--center .btn{margin-top:12px}

.vh{position:absolute!important;width:1px;height:1px;margin:-1px;padding:0;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap;border:0}

/* Компьютер: карточка-стекло по центру */
@container page (min-width:600px){
  .pg{padding-top:64px;gap:24px}
  .pg-main{padding:32px 28px;background:var(--olz-glass);border:1px solid var(--olz-outline-variant);border-radius:var(--olz-radius-card);-webkit-backdrop-filter:blur(20px);backdrop-filter:blur(20px)}
  .pg-main--center{padding-top:36px;padding-bottom:36px}
}
@media (prefers-reduced-motion:reduce){
  .fld-box,.btn{transition:none}
  .btn-spin{animation:none;border-color:var(--olz-on-primary);border-right-color:transparent}
}
/* ===== Подстановка рамки макета: страница во весь экран ===== */
html,body{margin:0;background:var(--olz-background)}
.viewport{min-height:100vh}"""

# --- Скрипт макета (без блока «только макет») ----------------------------------------------------------------------
_SCRIPT = r"""/* Скрипт страницы: пилюли, «Показать», кнопка. Тексты — texts.md §3, дословно.
   Без него страница работает: правила проверяет сервер. */
(function () {
  var MIN = 8, MAX = 128, DIGIT = /\d/;
  var T = {
    tooLong: 'Пароль длиннее 128 символов. Сократите его',   // page.form.error_too_long
    tooShort: 'Пароль короче 8 символов. Дополните его',     // page.form.error_too_short
    noDigit: 'В пароле нет цифры. Добавьте хотя бы одну',    // page.form.error_no_digit
    met: ', выполнено', notMet: ', не выполнено',            // page.form.rule_met_a11y / rule_not_met_a11y
    show: 'Показать', hide: 'Скрыть',                        // page.form.show / hide
    showA11y: 'Показать пароль', hideA11y: 'Скрыть пароль'   // page.form.show_a11y / hide_a11y
  };

  // Символы, а не UTF-16-единицы — как PasswordRules в приложении и JSON Schema.
  function check(v) {
    var n = Array.from(v).length;
    return { length: n >= MIN, fits: n <= MAX, digit: DIGIT.test(v), capital: v !== v.toLowerCase() };
  }
  // Одна ошибка, по приоритету: длиннее 128 → короче 8 → нет цифры.
  function errorOf(c) {
    if (!c.fits) return T.tooLong;
    if (!c.length) return T.tooShort;
    if (!c.digit) return T.noDigit;
    return null;
  }

  document.querySelectorAll('form[data-live]').forEach(function (form) {
    var input = form.querySelector('input[name="password"]');
    var field = input.closest('.fld');
    var err = field.querySelector('.fld-err');
    var toggle = form.querySelector('[data-toggle]');
    var btn = form.querySelector('button[type="submit"]');

    function showError(text) {
      field.classList.toggle('fld--error', !!text);
      if (text) { input.setAttribute('aria-invalid', 'true'); } else { input.removeAttribute('aria-invalid'); }
      err.hidden = !text;
      err.textContent = text || '';
    }

    function render(initial) {
      var c = check(input.value);
      form.querySelectorAll('[data-rule]').forEach(function (pill) {
        var met = !!c[pill.getAttribute('data-rule')];
        pill.classList.toggle('is-met', met);
        pill.querySelector('[data-a11y]').textContent = met ? T.met : T.notMet;
      });
      // Как на регистрации: «длиннее 128» — сразу; остальное держит выключенная кнопка.
      if (!initial || !c.fits) showError(c.fits ? null : T.tooLong);  // ошибку сервера при загрузке не стираем
      btn.disabled = !(c.length && c.digit && c.fits);
    }

    toggle.hidden = false;
    toggle.addEventListener('click', function () {
      var shown = input.type === 'text';
      input.type = shown ? 'password' : 'text';
      toggle.textContent = shown ? T.show : T.hide;
      toggle.setAttribute('aria-label', shown ? T.showA11y : T.hideA11y);
      toggle.setAttribute('aria-pressed', String(!shown));
      input.focus();
    });

    input.addEventListener('input', function () { render(false); });

    form.addEventListener('submit', function (e) {
      var e1 = errorOf(check(input.value));
      if (e1) { e.preventDefault(); showError(e1); input.focus(); return; }
      btn.setAttribute('aria-busy', 'true');
      btn.disabled = true;
      input.readOnly = true;      // не disabled: выключенное поле не уходит в POST
      toggle.disabled = true;
    });

    render(true);
  });
})();"""

_CHECK_ICON = '<svg class="pill-ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 16.2 4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4z"/></svg>'
_ICON_OK = (
    '<div class="ic ic--ok"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm-2'
    ' 15-5-5 1.4-1.4 3.6 3.6 7.6-7.6L19 8l-9 9z"/></svg></div>'
)
_ICON_EXPIRED = (
    '<div class="ic ic--err"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2a10 10 0 1 0 .01 20A10 10 0 0 0 12'
    ' 2zm0 18a8 8 0 1 1 0-16 8 8 0 0 1 0 16zm.5-13H11v6l5.2 3.2.8-1.3-4.5-2.7V7z"/></svg></div>'
)
_ICON_ERROR = (
    '<div class="ic ic--err"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm1'
    ' 15h-2v-2h2v2zm0-4h-2V7h2v6z"/></svg></div>'
)
_BANNER_ICON = (
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm1 15h-2v-2h2v2zm0-4h-2V7h2v6z"/>'
    "</svg>"
)

FORM_ACTION = "/password/reset"


@dataclass(frozen=True, slots=True)
class Page:
    status: int
    body: str


def _e(value: str) -> str:
    return html.escape(value, quote=True)


def _document(title: str, main: str, nonce: str, *, script: bool = False) -> str:
    script_tag = f'\n<script nonce="{nonce}">\n{_SCRIPT}\n</script>' if script else ""
    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta name="robots" content="noindex, nofollow">
<title>{_e(title)}</title>
<style nonce="{nonce}">
{_CSS}
</style>
</head>
<body>
<div class="viewport">
<div class="pg">
  <header class="pg-brand">
    <p class="pg-mark">{_e(PAGE_BRAND)}</p>
    <p class="pg-cap">{_e(PAGE_BRAND_CAPTION)}</p>
  </header>
{main}
</div>
</div>{script_tag}
</body>
</html>
"""


def _pill(rule: str, label: str, *, required: bool) -> str:
    cls = "pill pill--req" if required else "pill"
    return (
        f'<li class="{cls}" data-rule="{rule}">{_CHECK_ICON}{_e(label)}'
        f'<span class="vh" data-a11y>{_e(PAGE_FORM_RULE_NOT_MET_A11Y)}</span></li>'
    )


def form_page(*, email: str, token: str, nonce: str, error: str | None = None, server_error: bool = False) -> Page:
    """Форма. `error` — одна ошибка под полем (ответ сервера `422`); `server_error` — плашка (ответ `500`)."""
    field_cls = "fld fld--error" if error else "fld"
    invalid = ' aria-invalid="true"' if error else ""
    err_text = _e(error) if error else ""
    err_hidden = "" if error else " hidden"
    banner = (
        f'      <div class="banner" role="alert">\n        {_BANNER_ICON}\n'
        f"        <p>{_e(PAGE_FORM_ERROR_SERVER)}</p>\n      </div>\n"
        if server_error
        else ""
    )
    subtitle = _e(PAGE_FORM_SUBTITLE).replace(_e("{email}"), f'<span class="pg-email">{_e(email)}</span>')
    main = f"""  <main class="pg-main">
    <h1 class="pg-title">{_e(PAGE_FORM_TITLE)}</h1>
    <p class="pg-sub">{subtitle}</p>
    <form class="pg-form" method="post" action="{FORM_ACTION}" novalidate data-reset-form data-live>
      <input type="hidden" name="token" value="{_e(token)}">
      <input type="email" name="username" autocomplete="username" value="{_e(email)}" readonly hidden>
      <div class="{field_cls}">
        <label class="fld-label" for="pw">{_e(PAGE_FORM_LABEL)}</label>
        <div class="fld-box">
          <input class="fld-input" id="pw" name="password" type="password" autocomplete="new-password" autocapitalize="none" autocorrect="off" spellcheck="false"{invalid} aria-describedby="pw-err pw-rules">
          <button class="fld-toggle" type="button" aria-pressed="false" aria-label="{_e(PAGE_FORM_SHOW_A11Y)}" data-toggle hidden>{_e(PAGE_FORM_SHOW)}</button>
        </div>
        <p class="fld-err" id="pw-err"{err_hidden}>{err_text}</p>
      </div>
      <ul class="rules" id="pw-rules" aria-label="{_e(PAGE_FORM_RULES_A11Y)}">
        {_pill("length", PAGE_FORM_RULE_LENGTH, required=True)}
        {_pill("digit", PAGE_FORM_RULE_DIGIT, required=True)}
        {_pill("capital", PAGE_FORM_RULE_CAPITAL, required=False)}
      </ul>
{banner}      <button class="btn" type="submit"><span class="btn-label">{_e(PAGE_FORM_SUBMIT)}</span><span class="btn-spin" aria-hidden="true"></span></button>
    </form>
  </main>"""
    status = 500 if server_error else 422 if error else 200
    return Page(status, _document(PAGE_FORM_TITLE_TAG, main, nonce, script=True))


def done_page(*, nonce: str) -> Page:
    main = f"""  <main class="pg-main pg-main--center">
    {_ICON_OK}
    <h1 class="pg-display">{_e(PAGE_DONE_TITLE)}</h1>
    <p class="pg-text">{_e(PAGE_DONE_TEXT)}</p>
    <p class="pg-text pg-text--sec">{_e(PAGE_DONE_SESSIONS)}</p>
    <p class="pg-caption">{_e(PAGE_DONE_CLOSE)}</p>
  </main>"""
    return Page(200, _document(PAGE_DONE_TITLE_TAG, main, nonce))


def expired_page(*, nonce: str) -> Page:
    """Один экран на «устарела» и «уже использована»: почты нет, причина не раскрывается."""
    main = f"""  <main class="pg-main pg-main--center">
    {_ICON_EXPIRED}
    <h1 class="pg-display">{_e(PAGE_EXPIRED_TITLE)}</h1>
    <p class="pg-text">{_e(PAGE_EXPIRED_TEXT)}</p>
    <p class="pg-text pg-text--sec">{_e(PAGE_EXPIRED_ACTION)}</p>
  </main>"""
    return Page(410, _document(PAGE_EXPIRED_TITLE_TAG, main, nonce))


def error_page(*, nonce: str, retry_href: str = "") -> Page:
    """Сервер не смог проверить ссылку. Кнопка — ссылка на тот же адрес (`GET`, пустой `href`) или, после `POST`,
    на ссылку из письма (`retry_href`): повтор работает без JS."""
    main = f"""  <main class="pg-main pg-main--center">
    {_ICON_ERROR}
    <h1 class="pg-display">{_e(PAGE_ERROR_TITLE)}</h1>
    <p class="pg-text">{_e(PAGE_ERROR_TEXT)}</p>
    <a class="btn" href="{_e(retry_href)}">{_e(PAGE_ERROR_RETRY)}</a>
  </main>"""
    return Page(500, _document(PAGE_ERROR_TITLE_TAG, main, nonce))
