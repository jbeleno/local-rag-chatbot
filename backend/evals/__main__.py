"""Measure the search and the answers: ``python -m evals search|answers|injections``."""

import argparse
import asyncio
from pathlib import Path

from app.core.config import Settings
from evals.answers import answers_report, build_answerer, local_writer, run_answers
from evals.dataset import eval_library, load_questions
from evals.injections import injections_report, load_injections, run_injections
from evals.search import mean_reciprocal_rank, run_search, search_report


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m evals", description=__doc__)
    parser.add_argument("what", choices=("search", "answers", "injections"))
    parser.add_argument("--split", choices=("ajuste", "prueba"), help="solo ese corte")
    parser.add_argument("--no-rerank", action="store_true", help="busca sin reordenar")
    parser.add_argument("--noise", type=Path, help="fichero SQuAD con párrafos de relleno")
    parser.add_argument("--min-mrr", type=float, default=0, help="falla si la búsqueda baja de ahí")
    args = parser.parse_args()

    settings = Settings()
    if args.no_rerank:
        settings.enable_reranking = False
    questions = [q for q in load_questions() if args.split in (None, q.split)]
    injections = load_injections() if args.what == "injections" else []
    documents = [(i.name, i.text.encode()) for i in injections]

    with eval_library(settings.chunk_size, args.noise, documents) as library:
        if args.what == "search":
            ranked = run_search(library, questions, settings.enable_reranking)
            print(search_report(ranked))
            if (score := mean_reciprocal_rank(ranked)) < args.min_mrr:
                parser.exit(1, f"\nMRR {score:.3f}, por debajo de {args.min_mrr}\n")
            return
        print(f"Modelo: {settings.llm_model}")
        answerer, writer = build_answerer(library, settings), local_writer(settings)
        if args.what == "answers":
            print(answers_report(asyncio.run(run_answers(answerer, writer, questions))))
        else:
            print(injections_report(asyncio.run(run_injections(answerer, writer, injections))))


if __name__ == "__main__":
    main()
