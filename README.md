<p align="center"><img src="docs/cover.png" width="100%" alt="Stop typing your name. A job application form filled in by the tool, with one question left for you."></p>

# Job Auto Apply

**Fills in job application forms with your own answers. It never invents one.**

You write your details and answers once. The tool opens the form, fills it in, attaches your CV and tells you which questions still need you. It works with company forms on Greenhouse, Lever and Ashby.

> **Prefer that I set it up for you?** I install it on your computer, write the answers file with you and test it on real job ads. **€399, one time, VAT included.** [Write to me on LinkedIn](https://www.linkedin.com/in/giorgiognoli).

## Install

You need Python 3.9 or later.

```bash
git clone https://github.com/giorgiognol/job-auto-apply.git
cd job-auto-apply
pip install -r requirements.txt
playwright install chromium
cp me.example.json me.json
```

Open `me.json`, write your details and put your CV in the same folder.

## Use

**1. See the questions.** Nothing is typed or sent.

```bash
python3 apply.py questions https://jobs.lever.co/company/123
```

```
         ok  Full name  -> Ada Rossi
         ok  Email  -> ada@example.com
      empty  Current company
  no answer  Are you legally authorized to work in the country?  [Yes / No]
```

**2. Fill in the form.** The browser stays open. You check the form and press Submit.

```bash
python3 apply.py fill https://jobs.lever.co/company/123
```

**3. Submit by itself.** It submits only if every required question has an answer. You can give it more than one link.

```bash
python3 apply.py submit https://jobs.lever.co/company/123 https://jobs.ashbyhq.com/company/456
```

The results go in `applications.csv`. The tool never submits to the same link twice.

## Your answers

Add one line to `answers` for each question you meet:

```json
{"question": "authori[sz]ed to work in (italy|the eu)", "answer": "Yes"}
```

- `question` is part of the text of the question. It can be a [regular expression](https://docs.python.org/3/howto/regex.html).
- `answer` must be an option of the form, or start one.
- The first line that matches wins, so put the specific ones first.

Write exact patterns for work permits and visas. "Authorized to work" alone matches every country.

## When it stops

- A required question has no answer.
- The answer is not in the menu.
- The site asks for a captcha or an email code. The tool does not get around them.
- The site shows no confirmation after the click.

For gender, ethnicity, disability and similar questions, it picks "prefer not to say" when there is one, unless you wrote an answer.

## Limits

- **LinkedIn and Indeed are not included.** LinkedIn does not allow automated activity and can restrict your account.
- Some companies do not accept automated applications. Read the job ad first.
- Sites change their forms. If a field is missing, [open an issue](https://github.com/giorgiognol/job-auto-apply/issues) with the link.
- I tested filling on real forms of all three sites. I tested submitting on a sample form.
- It saves you typing. It does not make you a better match, so choose the jobs yourself.

## Privacy

Your details stay in `me.json` on your computer and go only to the form you choose. Git ignores `me.json`, `applications.csv` and your PDFs, so you do not publish them by mistake.

## Test

```bash
python3 -m unittest discover test
```

## License

[MIT](LICENSE). Made by [Giorgio Gnoli](https://github.com/giorgiognol), who sets up CRMs and builds automations for sales teams.
