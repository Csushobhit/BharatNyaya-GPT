from pathlib import Path

import pymupdf


DOCUMENTS = {
    "BNS": Path(
        "data/raw/bns/Bharatiya_Nyaya_Sanhita_2023.pdf"
    ),
    "CONSTITUTION": Path(
        "data/raw/constitution/Constitution_of_India_2026.pdf"
    ),
}


def show_page(name: str, page_number: int) -> None:
    path = DOCUMENTS[name]

    document = pymupdf.open(path)

    page = document[page_number - 1]

    print("\n" + "=" * 100)
    print(f"{name} — PAGE {page_number}")
    print("=" * 100)
    print(page.get_text("text"))

    document.close()


def main() -> None:
    # BNS: inspect transition from contents to substantive text
    for page in [3, 4, 5, 6, 7]:
        show_page("BNS", page)

    # Constitution: inspect transition from front matter to substantive text
    for page in [4, 5, 6, 7, 8, 9, 10]:
        show_page("CONSTITUTION", page)


if __name__ == "__main__":
    main()