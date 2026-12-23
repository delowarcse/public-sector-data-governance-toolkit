# Using data well: a one-page guide

For anyone who uses data in their work and does not think of themselves as a data person. Print it, share it, adapt it.

## Before you use a dataset, ask five questions

1. **What is it?** Read the description and the data dictionary. What does one row stand for: a person, a visit, a school, a month? What does each column mean, and in what unit?
2. **Who looks after it?** Every dataset should have an owner, who decides how it may be used, and a steward, who can answer questions about it. Ask them before you guess.
3. **Is it good enough for what I want to do?** No data is perfect. Check the quality report for the fields you rely on. A dataset can be fine for counting programs and poor for adding up their capacity.
4. **Is it recent enough?** Look at when it was last updated, and what period it covers.
5. **Am I allowed to use it this way?** Data collected for one purpose cannot always be used for another, especially if it holds personal information. If you are not sure, ask the owner or your privacy office.

## Reading a number

- **What is being counted?** Students, enrolments and referrals are different things. One student can have three referrals.
- **Out of what?** A rate needs a denominator. "40 complaints" means little without "out of 10,000 visits".
- **What is missing?** If a field is empty in a fifth of the rows, a total or an average speaks only for the rest. Watch for placeholders such as `-`, `null` or `999` that look like values but mean "unknown".
- **When?** A figure is true for a date and a period. Say which.
- **Codes are not numbers.** A school code or a postal code holds digits, but adding them up means nothing.

## Personal information

Personal information is anything about an identifiable person: a name, a phone number, a health number, but also a birth date, a postal code or gender, which together can point to one person.

- **Collect and keep only what the purpose needs.** If you would not miss a field, do not collect it.
- **Removing names is not enough.** In the synthetic records this toolkit tests on, birth date, gender and postal code together single out every one of 2,500 people.
- **Free text is the riskiest field.** Notes collect names, phone numbers and health details that nobody meant to record. Read before you share.
- **De-identified is not anonymous.** A de-identified copy is safer, but it can still sometimes be linked back to people. Sharing it still needs approval.
- **Never send personal information by e-mail attachment or shared link** unless that channel is approved for it. Ask where it should live.
- **Do not paste it into AI tools** your organization has not approved for that use.

## When something looks wrong

Tell the steward. A mistake fixed at the source is fixed for everyone; a mistake fixed in your own copy comes back next month. If you think personal information has gone somewhere it should not, tell your privacy office straight away: acting quickly limits the harm.

## Where to find out more

- The data catalogue: what datasets exist, who looks after them, and how good they are.
- The data dictionary for each dataset: what every field means.
- Your privacy office: anything about personal information.
- Three short notebooks that practise these ideas on real data: [Reading a data dictionary, Is this data good enough?, and Sharing data safely](notebooks.md).
