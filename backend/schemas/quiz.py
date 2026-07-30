# schemas/quiz.py
from pydantic import BaseModel
from typing import List

class Option(BaseModel):
    id: str
    text: str

class Question(BaseModel):
    id: str
    text: str
    options: List[Option]

class Quiz(BaseModel):
    id: str
    title: str
    questions: List[Question]

class AnswerSubmission(BaseModel):
    question_id: str
    selected_option_id: str

class QuizSubmission(BaseModel):
    quiz_id: str
    answers: List[AnswerSubmission]

class QuizResult(BaseModel):
    score: int
    total: int