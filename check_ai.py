"""Check your Gemini (or Azure) key: reads the two sample pictures and prints the fields."""
from pathlib import Path

from app import extract, llm

if not llm.provider():
    raise SystemExit("No AI key found. Set GEMINI_API_KEY in your .env file.")
print("Using:", llm.provider())
for kind, name in (("id", "id_card.png"), ("poa", "address_proof.png")):
    print(f"\n{name}")
    for field, value in extract.read(Path("sample_images", name).read_bytes(), kind).items():
        print(f"  {field}: {value}")
