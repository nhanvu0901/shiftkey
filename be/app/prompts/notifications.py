NOTIFICATION_QUESTIONS = {
    "category": {
        "type": "choice",
        "instructions": (
            "Classify this notification by its content and relevance to a student's "
            "work shifts, swimming/team activities, or school. Do not decide solely "
            "from the app, source or sender: any source may contain relevant information."
        ),
        "criteria": {
            "new_shift": "A work shift was newly scheduled or its time changed.",
            "swap_result": "The result of a request to swap or drop a work shift.",
            "team_schedule": "A swim meet, practice, warm-up, or team travel time.",
            "deadline": "A school, work or team task to submit or complete by a date (forms, records, quizzes).",
            "info_only": "Relevant work, swimming/team or school information without a schedule change or required action.",
            "not_related": "No useful work, swimming/team or school information, such as personal greetings, social media likes or unrelated promotions.",
        },
    },
}
