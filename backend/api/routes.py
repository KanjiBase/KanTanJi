# api/routes.py
from fastapi import APIRouter
from schemas.quiz import Quiz, Question, Option, QuizSubmission, QuizResult

quiz_router = APIRouter()

# Mock data for our template
SAMPLE_QUIZ = Quiz(
    id="q1",
    title="React Native & FastAPI Integration",
    questions=[
        Question(
            id="qst1",
            text="What is the modern standard for data validation in FastAPI?",
            options=[
                Option(id="opt1", text="Pydantic V2"),
                Option(id="opt2", text="Marshmallow"),
                Option(id="opt3", text="Django Forms")
            ]
        )
    ]
)

@quiz_router.get("/quizzes/{quiz_id}", response_model=Quiz)
def get_quiz(quiz_id: str):
    # Future modular expansion: Replace this with a database fetch via a service layer
    return SAMPLE_QUIZ

@quiz_router.post("/quizzes/{quiz_id}/submit", response_model=QuizResult)
def submit_quiz(quiz_id: str, submission: QuizSubmission):
    # Future modular expansion: Add real grading logic against a database
    score = 1 if submission.answers[0].selected_option_id == "opt1" else 0
    return QuizResult(score=score, total=1)