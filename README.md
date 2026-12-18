# ParcelDesk-AI

## Project Overview
ParcelDesk is an AI-powered customer support agent designed to
improve decision-making reliability through tool verification,
context management and automated evaluation.

## Author
Y V K Jayanth
Northeastern University
Agentic AI – Final Project

## Features
- AI-powered customer support
- Order tracking
- Return eligibility verification
- Conversation context isolation
- Automatic retry mechanism
- Human escalation
- Automated reliability evaluation
- Interactive performance dashboard

## Technology Stack
- Python
- Streamlit
- Ollama
- Qwen3:4B
- SQLite
- Pandas

## Installation

```bash
cd ParcelDesk_2.1
pip install -r requirements.txt
ollama pull qwen3:4b
python -m streamlit run app.py
```

## Evaluation

```bash
python evaluate.py --live --repeats 3
```

## Testing
- 50 evaluation scenarios
- 3 repetitions per scenario per agent
- 300 total evaluation conversations

## Improvements Beyond the Mini Project
- Independent tool verification
- Context isolation
- Multiple order detection
- Automatic retry mechanism
- Comparative performance analysis

## Limitations
The application uses sample order data and a local language model.
Performance may vary depending on model behavior and hardware.
