
#!/bin/bash

# Step 1: Install dependencies
pip install -r requirements.txt

# Step 2: Download NLTK data
python -c "import nltk; nltk.download('stopwords')"

# Step 3: Train Model
python model/train_model.py

# Step 4: Run API
uvicorn api.main:app --reload
