"""Lazy adapters to teammates' public APIs. No demo answers or replacement models."""
from __future__ import annotations


class Services:
    def __init__(self, analyzer, graph):
        self.analyzer = analyzer
        self.graph = graph

    def analyze(self, message):
        return self.analyzer().analyze_message(message)

    def retrieve(self, intent, entities, message, previous):
        from retrieval import retrieve
        return retrieve(self.graph(), intent, entities, message, previous=previous)

    def compare(self, question, intent, entities, result, models):
        from llm_layer import compare_answers
        return compare_answers(question, intent, entities, result, models)
