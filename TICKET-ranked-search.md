# LIB-7: Ranked book search by ISBN or title

**Type:** Feature · **Component:** Catalogue · **Priority:** High

## Summary

Add ranked search to the book list so librarians and visitors can find a book by its ISBN or title, even when they misspell the title.

## Background

The catalogue has 500 books, and many works appear in several editions with the same or similar titles (for example six editions titled *The Odyssey*, and *Hamlet* alongside *Hamlet: Third Series*). Today the only way to find a book is to page through the list 20 books at a time. People typing a title from memory often misspell it, and people holding a physical book want to type its ISBN.

## User stories

- As a **visitor**, I want to type a book's title, even misspelled, and see the book I meant near the top, so I can find and borrow it quickly.
- As a **librarian**, I want to type or paste an ISBN and get that exact edition first, so I can find a specific copy without browsing.
- As either, I want every edition of a title I type exactly to appear together, before books that are only similar.

## Scope

**In scope**

- A search box on the book list page (`/books/`). Searches use `?q=` on the same page.
- Matching on **ISBN** and **title** only.
- Ranking in three tiers, in this order:
  1. **Exact ISBN.** The query is a valid ISBN-13 or ISBN-10, with or without hyphens or spaces, and matches a book's stored ISBN-13.
  2. **Exact title.** The query equals a book's full stored title, ignoring letter case and extra spaces.
  3. **Similar title.** A fuzzy similarity score, kept only above a cutoff and ordered by score.
- Ties are broken by title, then by the order books were added, so pages don't shift between requests.
- Results keep the existing availability badges and pagination. Moving between pages keeps the search.
- Ranking settings (similarity weighting, cutoff, ignored words) are named constants in one module, so they can be tuned.
- A management command that prints the ranked results for a query with each result's tier and score, for tuning.
- Built with the Python standard library and Django only.

**Out of scope**

- Searching by author, description or publisher.
- Matching alternative titles (for example *1984* and *Nineteen Eighty-Four*).
- Partial-ISBN or fuzzy-ISBN matching.
- Search suggestions or autocomplete, and a search box in the site header.
- Changing the database or adding a search index.

## Acceptance criteria

**Search behaviour**

- [ ] The book list page shows a search box. Submitting it shows ranked results for the query.
- [ ] With an empty query, the page shows the full catalogue as it does today.
- [ ] The results heading shows how many books matched the query. When nothing matches, the page says so and offers a way back to all books.
- [ ] Next and Previous links keep the search query.
- [ ] Pagination on the All loans page still works as before.

**Ranking** (verified against the 500 sample books, with search cases separate from those used for tuning)

- [ ] **Exact ISBN:** searching an exact ISBN returns the matching edition first. This holds for the ISBN-13 with or without hyphens and for the equivalent ISBN-10.
- [ ] **Exact title:** searching an exact title places all editions with that title ahead of every near match.
- [ ] **Misspelled title:** each tested title misspelling returns the intended book in the top three. "The intended book" means a book whose stored title is the intended title, so any edition with that title counts.

**Quality**

- [ ] Tuning settings live in one place and are documented.
- [ ] The tuning command prints rank, tier, score, title and ISBN for a query.
- [ ] The full test suite passes.
- [ ] README documents searching and tuning.

## Notes

- The acceptance tests use the sample-books fixture, so changing that fixture may require updating them.
- Tuning is done with a separate set of sample searches. Settings must not be changed just to make an acceptance test pass.
