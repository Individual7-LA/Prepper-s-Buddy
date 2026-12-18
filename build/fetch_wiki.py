"""
Downloads the Wikipedia articles listed in titles.txt and saves their text.

It reads the English Wikipedia copy on Hugging Face (wikimedia/wikipedia,
Nov 2023), one big file at a time, keeps only the articles we want, and
deletes each file when it's done. You need: pip install pyarrow

    python fetch_wiki.py titles.txt ../app/data/wiki.json /tmp/parquet

Then build the pack:
    cd ../app && python build_pack.py --wiki data/wiki.json
"""

import concurrent.futures
import json
import os
import sys
import urllib.request

import pyarrow.parquet as parquet

FILE_COUNT = 41
FILE_URL = ("https://huggingface.co/datasets/wikimedia/wikipedia/resolve/main/"
            "20231101.en/train-{number:05d}-of-00041.parquet")


def main():
    titles_file, output_file, download_folder = sys.argv[1:4]
    os.makedirs(download_folder, exist_ok=True)

    with open(titles_file, encoding="utf8") as f:
        titles = [line.strip() for line in f if line.strip() and not line.startswith("#")]
    wanted = {title.lower() for title in titles}

    def search_one_file(number):
        local_path = os.path.join(download_folder, f"{number}.parquet")
        urllib.request.urlretrieve(FILE_URL.format(number=number), local_path)

        table = parquet.read_table(local_path, columns=["title", "text"])
        all_titles = table.column("title").to_pylist()

        matches = {}
        for row, title in enumerate(all_titles):
            if title.lower() in wanted:
                matches[title] = table.column("text")[row].as_py()

        os.remove(local_path)
        return matches

    found = {}
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        for matches in pool.map(search_one_file, range(FILE_COUNT)):
            found.update(matches)
            print(f"{len(found)} articles found so far", flush=True)

    with open(output_file, "w", encoding="utf8") as f:
        json.dump(found, f)

    found_lower = {title.lower() for title in found}
    missing = [title for title in titles if title.lower() not in found_lower]
    print("Missing:", missing)


if __name__ == "__main__":
    main()
