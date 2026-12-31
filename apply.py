#!/usr/bin/env python3
"""Fill in job application forms with your own answers. It never invents one.

  apply.py questions URL      list the questions of the form and the answers you already have
  apply.py fill URL [URL...]  fill in the form and leave it open: you check it and press Submit
  apply.py submit URL [...]   fill in and submit, only if every required question has an answer

Works with Greenhouse, Lever and Ashby forms. Your data stays in me.json, on your computer.
"""
import argparse, csv, json, re, sys, time
from pathlib import Path

HOSTS = re.compile(r"^https://([\w-]+\.)*(greenhouse\.io|lever\.co|ashbyhq\.com)/", re.I)
SENT = re.compile(r"application (has been |was |is )?(successfully )?(submitted|received|sent)|thank(s| you) (so much |very much )?for (applying|your application|submitting)|received your application|successfully (submitted|applied)", re.I)
CLOSED = re.compile(r"(job|position|posting).{0,40}(not found|no longer|closed|filled)|no longer (accepting|available|open)", re.I)
CODE = re.compile(r"(security|verification) code|enter the code", re.I)
PERSONAL = re.compile(r"\bgender|hispanic|latino|ethnic|\brace\b|racial|disabilit|veteran|sexual orient|pronoun|transgender|religio", re.I)
NO_ANSWER = re.compile(r"decline|prefer not|not wish|n.t wish|rather not|not to (say|answer|disclose)|do(n.t| not) want to", re.I)

# Reads the visible questions. Each field gets a data-n number, so that Python can find it again.
FIELDS = r"""() => {
  const text = e => e ? (e.innerText || e.textContent || '').replace(/\s+/g, ' ').trim() : '';
  const seen = new Set(), out = [];
  const visible = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 1 && r.height > 1 && s.visibility != 'hidden' && s.display != 'none'; };
  const box = e => e.closest('fieldset, [class*=fieldEntry], .application-question, .application-additional, .field-wrapper, .select__container') || e.closest('label') || e.parentElement;
  const own = e => (e.labels && text(e.labels[0])) || e.getAttribute('aria-label') || '';
  const title = (b, group) => {
    for (const x of b.querySelectorAll('.ashby-application-form-question-title, legend, .application-label .text, .application-label, .upload-label, label, h3, h4, p')) {
      if (x.querySelector('input, textarea, select')) continue;
      if (group && group.some(g => g.labels && [...g.labels].includes(x)) && !x.className.includes('question-title')) continue;
      if (text(x)) return x;
    }
    return null;
  };
  document.querySelectorAll('[data-n]').forEach(e => e.removeAttribute('data-n'));
  for (const e of document.querySelectorAll('input, textarea, select')) {
    if (seen.has(e) || e.disabled || ['hidden', 'submit', 'button', 'search', 'image', 'reset'].includes(e.type) || /captcha/i.test(e.name + e.id)) continue;
    if (e.closest('[class*=cookie], [id*=cookie], .iti__dropdown-content')) continue;
    const yesno = e.closest('.ashby-application-form-input-yesno');
    if (!yesno && e.type != 'file' && (e.getAttribute('aria-hidden') == 'true' || (e.tabIndex < 0 && !(e.labels && e.labels.length)))) continue;
    const n = out.length, b = box(e), f = {n, kind: 'text', options: [], value: '', required: false};
    let label = null;
    if (yesno) {
      f.kind = 'buttons';
      [...yesno.querySelectorAll('button')].forEach((o, i) => { o.dataset.n = n + '-' + i; f.options.push(text(o)); if (o.getAttribute('aria-pressed') == 'true') f.value = text(o); });
      label = title(b);
    } else if (e.type == 'radio' || e.type == 'checkbox') {
      const group = e.type == 'radio' ? [...document.querySelectorAll('input[type=radio]')].filter(x => x.name == e.name) : [...b.querySelectorAll('input[type=checkbox]')];
      group.forEach(x => seen.add(x));
      if (!group.some(x => visible(x) || (x.labels && x.labels[0] && visible(x.labels[0])))) continue;
      f.kind = e.type;
      group.forEach((x, i) => { x.dataset.n = n + '-' + i; f.options.push(own(x) || x.value); if (x.checked) f.value += (f.value ? '|' : '') + (own(x) || x.value); });
      f.required = group.some(x => x.required || x.getAttribute('aria-required') == 'true');
      label = title(b, group);
      if (!label) f.question = f.options[0];
    } else if (e.type == 'file') {
      if (!/resume|cv\b|curriculum|cover|letter|file|attach|upload/i.test(text(b)) || (!e.name && !e.id && !e.closest('[class*=fieldEntry]'))) continue;
      f.kind = 'file'; e.dataset.n = n; label = title(b); f.value = e.files.length ? e.files[0].name : '';
    } else {
      if (!visible(e)) continue;
      e.dataset.n = n;
      if (e.tagName == 'SELECT') { f.kind = 'select'; f.options = [...e.options].filter(o => o.value).map(text); f.value = e.value ? text(e.selectedOptions[0]) : ''; }
      else if (e.getAttribute('role') == 'combobox' || e.classList.contains('location-input')) { f.kind = 'menu'; f.value = text(b.querySelector('.select__single-value, .select__multi-value')) || e.value; }
      else { f.kind = ['number', 'date'].includes(e.type) ? e.type : 'text'; f.value = e.value; }
      label = (e.labels && e.labels[0] && !e.labels[0].querySelector('.application-label') ? e.labels[0] : null) || title(b);
    }
    const q = text(label) || f.question || own(e);
    f.required = f.required || e.required || e.getAttribute('aria-required') == 'true' || /[*✱]/.test(q) || !!(label && /_required_/.test(label.className)) || !!b.querySelector('.required');
    f.question = q.replace(/\s*[*✱]\s*/g, ' ').trim();
    out.push(f);
  }
  return out;
}"""


class Stop(Exception):
    """The form needs a person. The message says why."""


def load(path):
    path = Path(path).expanduser()
    if not path.is_file():
        sys.exit(f"{path} not found. Copy me.example.json to me.json and write your answers.")
    try:
        me = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        sys.exit(f"{path} is not valid JSON: {e}")
    missing = [k for k in ("first_name", "last_name", "email", "phone", "location", "cv") if not me.get(k)]
    if missing:
        sys.exit(f"Missing in {path}: {', '.join(missing)}")
    for k in ("cv", "cover_letter"):
        if me.get(k):
            me[k] = str((path.parent / Path(me[k]).expanduser()).resolve())
            if not Path(me[k]).is_file():
                sys.exit(f"{k}: {me[k]} not found")
    for a in me.setdefault("answers", []):
        try:
            re.compile(a["question"])
            a["answer"] + ""
        except (re.error, KeyError, TypeError) as e:
            sys.exit(f"Answer not valid in {path}: {a} ({e})")
    return me


def pick(options, wanted):
    """The option that is, or starts with, the answer. None when it is missing or in doubt."""
    clean = lambda x: re.sub(r"\W+", " ", x).strip().lower()
    w = clean(wanted)
    for found in ([o for o in options if clean(o) == w], [o for o in options if clean(o).startswith(w + " ")]):
        if len(found) == 1:
            return found[0]
    return None


def answer(f, me):
    """The answer from me.json, "" to leave the field empty, None when there is no answer."""
    q = f["question"]
    if f["kind"] == "file":
        if re.search(r"cover|letter", q, re.I):
            return me.get("cover_letter") or (None if f["required"] else "")
        return me["cv"] if re.search(r"resume|résumé|\bcv\b|curriculum", q, re.I) else (None if f["required"] else "")
    for a in me["answers"]:  # yours come first
        if re.search(a["question"], q, re.I):
            return pick(f["options"], a["answer"]) if f["options"] else a["answer"]
    if PERSONAL.search(q):
        return next((o for o in f["options"] if NO_ANSWER.search(o)), None if f["required"] else "")
    if f["kind"] in ("text", "menu"):
        for pattern, value in ((r"^(legal |preferred )?first name", me["first_name"]), (r"^(legal |preferred )?(last|family) name|^surname", me["last_name"]),
                               (r"^(your )?(full |legal )*name$", me["first_name"] + " " + me["last_name"]), (r"^(your )?e-?mail( address)?$", me["email"]),
                               (r"^(your )?(mobile |cell )?(phone|telephone)( number)?$", me["phone"]), (r"^(current |your )*(location|city)( \(city\))?$", me["location"]),
                               (r"linkedin", me.get("linkedin")), (r"^(your |personal )?(website|portfolio)( url)?$", me.get("website"))):
            if value and re.search(pattern, q, re.I):
                return value
    return None if f["required"] else ""


def shows(f, value, chosen=()):
    """Does the field really show the answer?"""
    if not value or f["kind"] == "file":
        return True
    if f["question"] in chosen and f["value"]:  # picked from the menu, which can show it in another way: Italy becomes +39
        return True
    if re.search(r"phone", f["question"], re.I):
        digits = lambda x: re.sub(r"\D", "", x)[-8:]
        return digits(f["value"]) == digits(value)
    if f["kind"] == "menu":
        return value.split(",")[0].lower() in f["value"].lower()
    return " ".join(f["value"].split()) == " ".join(value.split())


def put(page, f, value):
    """Writes one answer. Returns the options when a menu does not have it."""
    spot = page.locator(f'[data-n="{f["n"]}"]')
    if f["kind"] == "file":
        spot.set_input_files(value)
        page.wait_for_timeout(4000)  # some sites read the CV and fill in fields by themselves
    elif f["kind"] in ("radio", "checkbox", "buttons"):
        choice = page.locator(f'[data-n="{f["n"]}-{f["options"].index(value)}"]')
        try:
            choice.click(timeout=4000) if f["kind"] == "buttons" else choice.check(timeout=4000)
        except Exception:  # the site draws its own box over the real one
            choice.evaluate("e => ((e.labels && e.labels[0]) || e).click()")
    elif f["kind"] == "select":
        spot.select_option(label=value)
    elif f["kind"] == "menu":
        spot.click()
        spot.fill("")
        spot.press_sequentially(value.split(",")[0], delay=40)
        options = page.locator("[role=option]:visible, .dropdown-location:visible")
        try:
            options.first.wait_for(timeout=5000)
        except Exception:
            pass
        texts = options.all_inner_texts()
        choice = pick(texts, value) or pick(texts, value.split(",")[0])
        if choice is None:
            page.keyboard.press("Escape")
            spot.fill("")
            return texts[:6]
        options.nth(texts.index(choice)).click()
    else:
        spot.fill(value)


def open_form(page, url):
    if not HOSTS.match(url):
        raise Stop("Only Greenhouse, Lever and Ashby links work")
    reply = page.goto(url, timeout=60000)
    page.wait_for_timeout(3000)
    if (reply and reply.status >= 400) or CLOSED.search(page.inner_text("body")[:3000]):
        raise Stop("The job is closed or the page does not open")
    for _ in range(2):
        fields = page.evaluate(FIELDS)
        if {f["kind"] == "file" for f in fields} == {True, False}:  # a CV field alone: the form is still closed
            return fields
        button = page.locator("a:visible, button:visible").filter(has_text=re.compile(r"^\s*(apply( now| here| for (this|the) (job|position|role))?|application)\s*$", re.I)).first
        if not button.count():
            break
        button.click()
        page.wait_for_timeout(3000)
    raise Stop("No application form on this page")


def fill(page, me):
    """Fills in the form. Returns the questions that still need you."""
    uploaded, chosen, failed = False, set(), {}
    for _ in range(4):  # an answer can open new questions, and reading the CV can change the fields
        changed = False
        for f in sorted(page.evaluate(FIELDS), key=lambda f: f["kind"] != "file"):
            value = answer(f, me)
            if not value or f["question"] in failed or (f["kind"] == "file" and uploaded) or (f["kind"] != "file" and shows(f, value, chosen)):
                continue
            options = put(page, f, value)
            if options is not None:
                failed[f["question"]] = f'{f["question"]}  ("{value}" is not in the menu: {" / ".join(options) or "empty"})'
            elif f["kind"] == "menu":
                chosen.add(f["question"])
            changed = True
            if f["kind"] == "file" and value == me["cv"]:
                break  # the page can be drawn again: read the fields from the start
        uploaded = uploaded or changed
        page.wait_for_timeout(500)
        if not changed:
            break
    fields = page.evaluate(FIELDS)
    wrong = [f["question"] for f in fields if f["question"] not in failed and not shows(f, answer(f, me), chosen)]
    if wrong:
        raise Stop("These fields do not keep the answer: " + "; ".join(wrong))
    return [f["question"] for f in fields if f["required"] and answer(f, me) is None] + list(failed.values())


def challenge(page):
    return any(f.is_visible() and (f.bounding_box() or {}).get("height", 0) > 200 for f in page.locator("iframe[src*='bframe'], iframe[src*='hcaptcha'], iframe[title*='challenge']").all())


def submit(page):
    """One click. Without a confirmation on the page, the application counts as not confirmed."""
    button = page.get_by_role("button", name=re.compile(r"^submit( (your |my )?application)?$", re.I)).first
    if not button.count() or button.is_disabled():
        raise Stop("The submit button is missing or disabled")
    before = page.inner_text("body")
    try:
        button.click()
        for _ in range(20):
            page.wait_for_timeout(1500)
            now = page.inner_text("body")
            if SENT.search(now) and not SENT.search(before):
                return
            if challenge(page):
                raise Stop("The site shows a captcha: finish this one yourself")
            if CODE.search(now) and not CODE.search(before):
                raise Stop("The site sent a code to your email: finish this one yourself")
    except Stop:
        raise
    except Exception:
        pass  # after the click the application may have left: never report it as not sent
    raise Stop("Submitted, but the site showed no confirmation. Check your email before you try again")


def log(path, url, result):
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["date", "url", "result"])
        w.writerow([time.strftime("%Y-%m-%d %H:%M"), url, result])


def done(path, url):
    """Already submitted, or submitted without a confirmation: never send it twice."""
    if not path.exists():
        return False
    with open(path, newline="", encoding="utf-8") as fh:
        return any(r["url"] == url and r["result"].lower().startswith("submitted") for r in csv.DictReader(fh))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=("questions", "fill", "submit"))
    p.add_argument("url", nargs="+")
    p.add_argument("--me", default="me.json", help="file with your answers (default me.json)")
    a = p.parse_args()
    me, book = load(a.me), Path(a.me).expanduser().parent / "applications.csv"
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=a.command == "questions")
        for url in dict.fromkeys(a.url):
            print(f"\n{url}")
            if a.command == "submit" and done(book, url):
                print("  Already submitted. Skipped.")
                continue
            page = browser.new_page()
            try:
                fields = open_form(page, url)
                if a.command == "questions":
                    for f in fields:
                        value = answer(f, me)
                        mark = "  no answer" if value is None else "      empty" if value == "" else "         ok"
                        print(f"{mark}  {f['question']}" + (f"  [{' / '.join(f['options'][:6])}]" if value is None and f["options"] else "") + (f"  -> {value}" if value else ""))
                    continue
                missing = fill(page, me)
                for q in missing:
                    print(f"  no answer  {q}")
                if a.command == "fill":
                    input("  Check the form in the browser and submit it yourself. Then press Enter here. ")
                elif missing:
                    raise Stop(f"Not submitted: {len(missing)} questions have no answer")
                else:
                    submit(page)
                    log(book, url, "submitted")
                    print("  Submitted, and the site confirmed it.")
            except Exception as e:
                reason = str(e).splitlines()[0]
                print(f"  {reason}")
                if a.command == "submit":
                    log(book, url, reason)
            finally:
                page.close()
        browser.close()


if __name__ == "__main__":
    main()
