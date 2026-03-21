
# Natalie *Port*mandeau 🎬

> *Two films. One title. Spot the splice.*

A word game for cinephiles. A **Natalie Portmandeau** is a portmanteau title formed by fusing two real movie titles at a shared word or syllable — like *The Grand Budapest **Hotel** Rwanda*, or *The Truman **Show**girls*. Read the blended plot description and name both films.

**[Play it here →](https://kyletscheer.github.io/natalie_portmanteau)**

---

## How It Works

The game gives you a single plot description that secretly fuses the stories of two films. Your job is to identify both films by typing their titles into separate inputs. On a correct solve, the two film cards animate together to reveal the portmanteau title with the shared overlap word highlighted in gold.

- **6 attempts** per puzzle before game over
- **3 hints** unlock progressively after each wrong guess — choose from release year, TMDB rating, or a blurred poster (partially revealed, fully unblurred on solve)
- **Today's Puzzle** — the same seeded puzzle for every player on a given day
- **Random mode** — endless stream, prioritises puzzles you haven't seen
- **Share button** — copies a spoiler-free emoji result card to clipboard
- Stats and puzzle state persist across sessions via `localStorage`

---

## Project Structure

```
natalie_portmanteau/
├── index.html              # The entire game — single file, no build step
├── puzzles.json            # Generated puzzle data (see Pipeline below)
├── build_puzzles.py        # Data pipeline: CSV → puzzles.json
├── extract_for_llm.py      # Generates LLM batch prompt files for clue writing
├── merge_clues.py          # Merges LLM-generated clues back into puzzles.json
└── llm_batches/            # (gitignored) Batch prompt files and LLM responses
    ├── system_prompt.txt
    ├── batch_01.txt … batch_N.txt
    ├── index.txt
    └── responses/
```

---

## The Data Pipeline

Puzzle data is generated from the [TMDB Movies Dataset](https://www.kaggle.com/datasets/asaniczka/tmdb-movies-dataset-2023-930k-movies) on Kaggle (1M+ rows).

### 1. Generate `puzzles.json`

```bash
pip install pandas tqdm
python build_puzzles.py --csv your_tmdb_file.csv --out puzzles.json
```

This filters to English-language, released films, sorts by vote count, and scans the top 10,000 for valid portmanteau pairs. Two overlap types are detected:

| Type | Example |
|---|---|
| **Exact word** | `Hotel` — *The Grand Budapest **Hotel*** + ***Hotel** Rwanda* |
| **Syllable prefix** | `Man` — *Rain **Man*** + ***Man**hattan* |

Franchise pairs (sequels sharing a franchise name) are automatically filtered out. Each combo gets a `"clue": ""` field — empty until you write one.

Re-running the pipeline preserves any clues you've already written.

### 2. Write Clues

Clues are hand-written blended plot descriptions — one per portmanteau pair. To make this tractable at scale, use the LLM batch workflow:

```bash
# Extract combos with no clue into compact batch prompt files
python extract_for_llm.py --json puzzles.json --tier 1000 --batch-size 25 --out-dir llm_batches

# Paste system_prompt.txt + each batch_N.txt into your LLM of choice
# Save responses as llm_batches/responses/batch_01_response.txt etc.

# Merge all responses back into puzzles.json
python merge_clues.py --json puzzles.json --index llm_batches/index.txt --responses llm_batches/responses/
```

Or edit `puzzles.json` directly — find any combo and fill in its `"clue"` field. It becomes playable immediately on next page load.

### 3. Deploy

Copy `index.html` and `puzzles.json` to your GitHub Pages branch. No build step, no dependencies, no server.

```bash
git add index.html puzzles.json
git commit -m "Update puzzles"
git push
```

---

## Combo Tiers

The pipeline tags every combo with the tiers both films qualify for. The All Combos tab lets players filter by tier:

| Tier | Films included | Approx combos |
|---|---|---|
| Top 100 | Most-voted 100 films | ~9 |
| Top 500 | Most-voted 500 films | ~68 |
| Top 1,000 | Most-voted 1,000 films | ~275 |
| Top 10,000 | Most-voted 10,000 films | ~28,000 |

---

## Running Locally

Because the game fetches `puzzles.json` via `fetch()`, you need a local HTTP server — opening `index.html` directly as a file won't work.

```bash
# Python (simplest — no install needed)
python -m http.server 8000
# then open http://localhost:8000

# Node
npx serve .
```

---

## Tech Stack

| | |
|---|---|
| **Frontend** | Vanilla HTML/CSS/JS — single file, no framework |
| **Fonts** | Playfair Display, DM Mono, DM Sans (Google Fonts) |
| **Icons** | Font Awesome 6 (CDN) |
| **Data** | TMDB dataset via Kaggle |
| **Hosting** | GitHub Pages |
| **State** | `localStorage` (no backend) |
| **Puzzle seeding** | LCG (linear congruential generator) keyed on date string |

---

## Acknowledgements

- Movie data from [The Movie Database (TMDB)](https://www.themoviedb.org/) via the [Kaggle TMDB dataset](https://www.kaggle.com/datasets/asaniczka/tmdb-movies-dataset-2023-930k-movies)
- Portmanteau concept inspired by the classic wordplay format; game design and implementation original
- Clues written with assistance from Claude (Anthropic)

---

## License

MIT — do whatever you like, credit appreciated.

---

*Made by [Kyle Scheer](https://kylescheer.com)*