# Demo script: ranked book search

*Lines in [brackets] are stage directions. Don't read them aloud. Everything else is meant to be said as written.*

---

## 1. Opening

Today I'm adding search to our Django library app.

The goal: librarians and visitors should be able to find a book by its ISBN or its title, even when they misspell the title. I'll tune the ranking on some sample searches, and then check it against a separate set of test cases I'll write before tuning.

Here's the starting point. *[Open the Books page in the browser.]* We have 500 books, twenty to a page, and the only way to find something is to page through. Many of these books are different editions of the same work. There are six editions called *The Odyssey*, and *Hamlet* sits next to *Hamlet: Third Series* and *Hamlet First Quarto*. That's what makes ranking interesting.

---

## 2. The ticket

Before writing any code, I wrote a ticket. *[Open the ticket file at the root of the project.]*

The summary is one sentence: ranked search by ISBN or title, tolerant of misspelled titles.

The important part is the ranking. Results come in three tiers, always in this order:

- First, an **exact ISBN**. People can type it with or without hyphens, and as the old ten-digit ISBN or the new thirteen-digit one.
- Second, an **exact title**, meaning exactly what's stored in the title column, ignoring capital letters and extra spaces.
- Third, **similar titles**, which is where misspellings get caught, best match first.

Some things are deliberately out of scope: searching by author or description, and matching alternative titles like *1984* and *Nineteen Eighty-Four*.

And here are the three acceptance criteria I'll be held to:

- An exact ISBN returns the matching edition first.
- An exact title puts every edition with that title ahead of anything that's only similar.
- Each tested misspelling returns the intended book in the top three. "The intended book" means any edition with that title, because when six editions share a title, they'll tie.

One more rule in the ticket: tuning uses its own sample searches, and I don't change settings just to make an acceptance test pass.

---

## 3. Why no extra packages

A quick word on tools. Django has excellent ranked, typo-tolerant search, but it only works on PostgreSQL, and this app uses SQLite. SQLite has its own full-text search, but it doesn't handle typos, and Django's ORM doesn't support it.

So I'm using two modules from Python's standard library: difflib, which measures how similar two pieces of text are, and unicodedata, which lets me ignore accents. For a catalogue of a few thousand books, scoring them in Python is fast enough.

---

## 4. Branch and ticket commit

*[In the terminal, switch to main, pull, and create a branch called feature/ranked-search.]*

I'm working on a feature branch. My first commit is just the ticket, so the history shows what was asked for before any code exists.

---

## 5. Acceptance tests first

Next, before writing the search itself, I write the acceptance tests. I'm doing this first on purpose. If I wrote them after tuning, I'd be tempted to pick cases I already knew would pass.

*[Open a new test file in the catalogue app's tests folder for the search acceptance tests.]*

These tests load the 500 sample books and check the three criteria from the ticket.

For **ISBN**: six cases. The same Penguin *Pride and Prejudice* typed four ways: plain thirteen digits, with hyphens, as a ten-digit ISBN, and as a ten-digit ISBN with hyphens. Then one with spaces around and inside it, and one more book.

For **exact titles**: *Pride and Prejudice*, *Things Fall Apart*, *Dune*, *Macbeth*, *Hamlet* and *The Odyssey*, some typed in lower case or all capitals. For each one, every edition with that exact title must come before any near match. There's also a check that most of these titles really do have near matches, otherwise the test would prove nothing.

For **misspellings**: thirty of them, each for a different book. "Frankenstien", "Mobey Dick", "Catcher in the Ry", "Les Miserables" without the accent, "War and Piece", and so on. For each one, the intended book must be in the top three.

Right now these tests can't even run, because the search doesn't exist yet. *[Commit the acceptance tests.]*

---

## 6. The search module

Now the search itself. *[Create a new search module in the catalogue app.]*

At the top are the **tuning settings**, so they're easy to find:

- the share of the score that comes from comparing whole titles, versus matching individual words;
- the minimum score a similar title needs to appear at all;
- a short list of words too common to tell titles apart, like "the", "of" and "and".

I'm starting with deliberately untuned values: half whole-title and half word matching, and a cutoff of 0.75.

Then the pieces:

- A **fold** step that lower-cases text, strips accents and punctuation, and tidies spaces. "Les Misérables" and "les miserables" end up the same.
- **ISBN handling.** The app already has ISBN helpers for the book form, so I reuse them. If the query is a valid ISBN, ten or thirteen digits, it's converted to the thirteen-digit form we store.
- An **exact-title key**: the stored title, ignoring capitals and extra spaces, and nothing else, so "Hamlet: Third Series" is not the same title as "Hamlet".
- The **similarity score.** Two measurements blended together. One compares the whole query with the whole title. The other takes each word of the query, finds its closest word in the title, and averages those. The word-level part matters: "Hmlet" against "Hamlet: Third Series" scores poorly as a whole, but "hmlet" against the word "hamlet" scores very well.
- The **search** itself goes through every book and puts it in a tier: exact ISBN, exact title, or similar title if it clears the cutoff. It sorts by tier, then score, then title, then the order the book was added. That last part keeps editions with identical titles in a stable order, so pages don't shuffle.
- Finally, a helper turns the ranked list into a normal Django queryset, keeping that order and including the availability counts the page already shows.

*[Commit the search module.]*

---

## 7. A command for tuning

To tune, I need to see the scores, so I add a small management command. You give it a query, and it prints each result's rank, tier, score, title and ISBN, plus the current settings.

*[Create the search_books command. Then in the terminal, run it with the query "Hmlet".]*

Look at this: "Hmlet" finds one book, the edition simply called *Hamlet*. There are five Hamlet editions in the catalogue. The other four have longer titles, so they don't clear the cutoff. Remember that. We'll come back to it when tuning.

*[Commit the command.]*

---

## 8. Wiring it into the page

Now the page. *[Open the catalogue views.]*

The book list view reads the "q" parameter from the address. If it's there, the view returns the ranked results; if not, the full catalogue as before. It also passes the query to the template.

*[Open the book list template.]*

In the template I add:

- a search box with a label for screen readers;
- a results line: "5 results for Hmlet", with a link to clear the search;
- a separate "No books match" message with a button to show all books, so it doesn't say "No books yet" when the catalogue is full.

*[Open the shared pagination template.]*

Here's a subtle one. The Next and Previous links were hard-coded to just the page number, so going to page two would lose your search. Django has a built-in template tag that keeps the current query string and changes only the page. This same template is used on the librarians' All loans page, and because the tag keeps whatever parameters are there, that page still works unchanged.

*[In the browser, search for Hmlet to show the page working.]*

---

## 9. Unit and page tests

Next, regular tests. *[Open a new test file for search.]* These cover:

- the helpers: folding text, recognising ISBNs, and the exact-title key;
- ranking: exact ISBN beats everything, exact titles come next regardless of capitals, ties are stable, and unrelated titles are left out;
- the page: the search box, the results count, ISBN search, the no-matches message, that a blank search shows everything, that the query is escaped, and that page two keeps the search;
- that the All loans pagination still works;
- and the tuning command.

*[Run the search tests.]*

One failed, and it was a real bug. Two books had the same title, but one was stored with a double space. My tie-break compared raw titles, so the double space sorted first. The fix was to break ties on the same normalised title I use for exact matching. *[Show the one-line fix, run the tests again: all pass.]* I'm still not running the acceptance tests yet. They stay untouched until tuning is done.

---

## 10. Tuning

Now tuning, the heart of the demo. I have fifteen sample searches, all for books that are not in the acceptance tests: "Hmlet", "grate expectashuns", "the hobit", "pride and prejudise", "odysee", "macbth", "dune mesiah", "count of monty cristo", and so on. I also have four searches that should return nothing or very little: "war", "the", "zzzz" and "xyz".

For each search I look at three things: where the intended book ranks, how many of its editions are found, and how many results come back in total.

*[Run the tuning searches with the starting settings.]*

With the starting settings, fourteen out of fifteen put the right book first. But:

- "odysee" finds nothing at all;
- "Hmlet" finds only one of five Hamlet editions, "macbth" one of four, "the hobit" one of three;
- and "war" returns nothing, although we have *War and Peace* and *The War of the Worlds*.

The pattern is that longer titles are being punished by the whole-title comparison. So I shift the weight toward word matching, from half to 0.3, and lower the cutoff from 0.75 to 0.65.

*[Change the two settings and run the tuning searches again.]*

Now all fifteen put the intended book first, and every edition is found. "war" returns the War titles and nothing else.

Then I check how low the cutoff can go. *[Try a cutoff of 0.6.]* At 0.6, searching for just "the" returns *Othello*, which is junk. So 0.65 is the floor, and that's where I leave it.

*[Run the command for "Hmlet" again.]* All five Hamlet editions now, the plain *Hamlet* first, then the longer titles. *[Run it for "war".]* And "war" gives *War and Peace*, *The Art of War* and *The War of the Worlds*.

*[Commit the tuning change. Read out the commit message: what was wrong with 0.5 and 0.75, and why 0.65 is the floor.]*

---

## 11. The moment of truth

Tuning is done, so now, for the first time, I run the acceptance tests I wrote before tuning.

*[Run the acceptance tests.]*

All four pass: the six ISBN cases, the six exact-title cases and all thirty misspellings. The requirement was the top three, but I checked: every one of the thirty ranks the intended book first.

---

## 12. Final checks

*[Run the full test suite.]* The whole suite passes.

*[In the browser, show three searches.]*

- "Hmlet": five results, plain *Hamlet* first.
- The ten-digit ISBN with hyphens for *Pride and Prejudice*: the Penguin edition, first.
- "zzzz": the no-matches message.

One thing I checked rather than assumed: the stylesheet. The search box only uses styles the site already has, so the compiled CSS doesn't need rebuilding.

*[Open the README.]* Finally, I document searching and tuning in the README: the three tiers, what each setting does, how to use the tuning command, and the rule about not tuning against the acceptance tests.

---

## 13. Commits and pull request

*[Show the commit list for the branch.]*

The branch tells the story in order: the ticket, the acceptance tests, the search module with its starting settings, the tuning command, the tuning change with its reasons, the page, the tests, and the docs.

*[Push the branch and open the pull request on GitHub.]*

The pull request links the ticket and has a small table of the tuning: each setting, before and after, and why. It also lists the acceptance results and a couple of follow-ups I noticed but kept out of scope.

---

## 14. Review

Then I ran a code review on the pull request. It found real things:

- **Very long searches were slow.** A search a few thousand characters long took about ten seconds, and you don't need to log in to search. Now queries are cut to a hundred characters before scoring, and the search box has the same limit. That same long search now takes under half a second.
- **Titles in other scripts**, like Russian or Greek, could never be found, because folding threw away anything that wasn't a Latin letter. Now it keeps letters from any script and only strips accents.
- **The results count was capped at a hundred**, so the heading could undercount. Since the cutoff already limits results to relevant titles, I removed the cap.
- **Accents typed a different way**, which some keyboards and copy-paste produce, could miss the exact-title tier. Titles are now compared in one standard Unicode form.
- **The tuning command** misbehaved with a limit of zero, so that's rejected now.

One suggestion I didn't take: every results page re-runs the scoring. On 500 books that's about a seventh of a second, which fits the ticket. Caching would make results go stale for a while after a librarian adds a book, so I left it as a follow-up.

*[Run the full test suite again.]* Everything passes, and the acceptance tests didn't need a single change.

---

## 15. Wrap-up

So, to recap:

- A ticket with clear acceptance criteria came first.
- Acceptance tests were written before tuning and kept separate from it.
- The search uses just Python's standard library and Django: three tiers, and a similarity score that handles misspellings.
- Tuning was done with a separate set of searches and a small command that shows the scores, and every change is explained in the history.
- The acceptance tests passed the first time they ran, with every misspelling ranked first.

The pull request is open and ready for review. Thanks for watching.
