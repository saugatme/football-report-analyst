# %% [markdown]
# # Football RAG: first steps
#
# RAG means Retrieval-Augmented Generation: find relevant information, then
# give it to a language model to help answer a question.
#
# In VS Code, click "Run Cell" above a cell to run it separately.
# Run the cells in order. No downloads, API keys, or paid calls are needed.

# %% [markdown]
# ## Step 1: load a small document
#
# We start with a short example in memory. Run the next cell to inspect it.

# %%
document = {
    "source": "Football basics — learning example",
    "text": (
        "A football match is played between two teams. "
        "Each team may have up to eleven players on the pitch, including a goalkeeper. "
        "A standard match has two halves of 45 minutes each. "
        "A goal is scored when the whole ball crosses the goal line between the posts "
        "and under the crossbar, provided no offence has been committed by the scoring team."
    ),
}

print("Source:", document["source"])
print(document["text"])

# %% [markdown]
# ## Step 2: split the document into passages
#
# Smaller passages, called chunks, let us select the part relevant to a question.
# For this short example, each sentence is one chunk.
# We keep the source attached so we can cite it later.

# %%
import re

sentences = re.split(r"(?<=[.!?])\s+", document["text"].strip())
chunks = [
    {"id": index, "text": sentence, "source": document["source"]}
    for index, sentence in enumerate(sentences, start=1)
    if sentence
]

for chunk in chunks:
    print(f"Chunk {chunk['id']}: {chunk['text']}\n")

# %% [markdown]
# ## Step 3: retrieve a relevant chunk
#
# Retrieval means finding evidence that could answer a question.
# We start with a simple method: count words shared by the question and each
# chunk, ignoring a few common words. This is keyword search, not yet semantic
# search. It cannot reliably understand synonyms or meaning.

# %%
question = "How many players may each team have on the pitch?"

stop_words = {"a", "an", "the", "is", "are", "of", "to", "in", "on", "how", "many"}


def keywords(text):
    return set(re.findall(r"\b\w+\b", text.lower())) - stop_words


question_words = keywords(question)
ranked_chunks = sorted(
    chunks,
    key=lambda chunk: len(question_words & keywords(chunk["text"])),
    reverse=True,
)
best_chunk = ranked_chunks[0]
shared_words = question_words & keywords(best_chunk["text"])

print("Question:", question)
if shared_words:
    print("Retrieved passage:", best_chunk["text"])
    print("Source:", best_chunk["source"])
    print("Matching words:", ", ".join(sorted(shared_words)))
else:
    print("No matching passage found.")
