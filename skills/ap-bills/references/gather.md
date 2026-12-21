# Gather mode

Collect vendor invoices from the user's sources and file them in the storage folder that extraction reads, in the right month folder. Gathering only reads sources: it never changes, labels or replies to a message. In storage it only adds files and missing month folders, never overwrites or deletes.

Working files go in `ENTITY/gather/` (`files/`, `work/`, `results.json`). Settings come from `/setup`: `sources`, `storage` (folder, layout, example) and `company`.

**Period.** The month or range given. With none and a person present, ask (this month, last month, last 3 months, this financial year, or dates). An unattended run gathers the current month. Search each source from one month before the start, since invoices arrive late, and keep only invoices dated inside the period.

**Find.** In each source account, within its scope, find messages and files that carry a PDF or image, or say invoice, bill, receipt or payment due. Open nothing else. Skip any id already in `results.json`. A source that cannot be read is reported, and the others go on.

**Read.** Download each candidate and hash it (SHA-256): the same hash as another file is one invoice, filed once, with every source listed. Read each file as `REFS/reading.md` says, on the provider's smallest model (for example Haiku, Luna or Flash-Lite), up to 5 at a time; one tier up only for a retry.

**Decide.** A record is **confident** when it is a vendor invoice billed to this company, vendor, number, date and total each read at 0.9 or more, it is not already in storage or in the books (same name and size, or same vendor and number), and it has one clear month folder. Anything else needs review, with every reason. Personal documents (country rules and the company's rules) need review as `Personal?`.

**File.** The folder comes from the printed invoice date and `storage.layout`, like the user's own month folders. Keep the original file name; if it is taken, use `<vendor> <invoice number>.pdf`.

**Ask once.** Say how many are confident and where they land, and ask: "Upload N invoices to <folder>?" On yes, upload them one at a time and list the folder to check each one. An unattended run uploads only when `gather.auto_upload` is true.

**Sheet.** Put every record in the gathering workbook (ground-rules' `references/review-sheet.md`). Fact columns: File, Invoice date, Vendor, Invoice number, Total, Currency, Source, Folder. Approved rows are uploaded on the person's next "go". In chat: the link, the totals, and one line per source account (gathered, needing review, or why it could not be read).

When the user asks to add or stop watching an account, change `sources` here on their yes; nothing is disconnected in Composio.

Next: `/ap-bills extract <YYYY-MM>`.
