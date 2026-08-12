from legal.ingestion.loaders.pdf_loader import PDFLoader


PDF_PATH = "data/raw/constitution/Constitution_of_India_2026.pdf"


def print_pages(start_page: int, end_page: int) -> None:
    raw_document = PDFLoader().load(PDF_PATH)

    for page in raw_document.pages:
        if start_page <= page.pdf_page_number <= end_page:
            print(
                f"\n===== PAGE {page.pdf_page_number} ====="
            )
            print(page.text)


if __name__ == "__main__":
    print("=== PAGES 145-175 ===")
    print_pages(145, 175)

    print("\n\n=== PAGES 215-225 ===")
    print_pages(215, 225)

    print("\n\n=== PAGES 265-285 ===")
    print_pages(265, 285)