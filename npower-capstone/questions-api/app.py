import json
import os
from pathlib import Path

import boto3
from boto3.dynamodb.conditions import Key
from flask import Flask, jsonify

app = Flask(__name__)

catalog_path = Path(__file__).with_name("catalog.json")
catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
questions_table = boto3.resource("dynamodb").Table(os.environ["QUESTIONS_TABLE"])


@app.after_request
def allow_local_frontend(response):
    response.headers["Access-Control-Allow-Origin"] = "http://localhost:8000"
    return response


@app.get("/health")
def health():
    return jsonify(status="ok")


def load_questions(set_id):
    query = {"KeyConditionExpression": Key("setId").eq(set_id)}
    questions = []

    while True:
        page = questions_table.query(**query)
        for item in page["Items"]:
            item.pop("setId")
            item["number"] = int(item["number"])
            questions.append(item)

        next_key = page.get("LastEvaluatedKey")
        if not next_key:
            return questions
        query["ExclusiveStartKey"] = next_key


@app.get("/api/quiz-data")
def get_quiz_data():
    sets = []
    for entry in catalog["sets"]:
        questions = load_questions(entry["id"])
        sets.append({**entry, "count": len(questions), "questions": questions})

    return jsonify({**catalog, "sets": sets})