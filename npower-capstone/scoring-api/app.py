import os

import boto3
from flask import Flask, jsonify, request

app = Flask(__name__)
VERSION = "scoring-v1"

answer_table = boto3.resource("dynamodb").Table(os.environ["ANSWER_TABLE"])


@app.after_request
def allow_local_frontend(response):
    response.headers["Access-Control-Allow-Origin"] = "http://localhost:8000"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return response


@app.get("/health")
def health():
    return jsonify(status="ok")


@app.get("/api/scoring/version")
def version():
    return jsonify(version=VERSION)


@app.post("/api/score")
def score():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify(error="Send a JSON object"), 400

    set_id = body.get("setId")
    number = body.get("number")
    selected = body.get("selected")

    if type(set_id) is not int or type(number) is not int:
        return jsonify(error="setId and number must be integers"), 400

    if not isinstance(selected, list) or not selected or not all(
        isinstance(letter, str) for letter in selected
    ):
        return jsonify(error="selected must be a nonempty list of letters"), 400

    result = answer_table.get_item(Key={"setId": set_id, "number": number})
    question = result.get("Item")
    if question is None:
        return jsonify(error="Question not found"), 404

    allowed_letters = set(question["allowedChoices"])
    if not set(selected).issubset(allowed_letters):
        return jsonify(error="One or more selected choices are invalid"), 400

    return jsonify(
        isCorrect=set(selected) == set(question["correct"]),
        correct=question["correct"],
        explanation=question.get("explanation", ""),
        version=VERSION,
    )