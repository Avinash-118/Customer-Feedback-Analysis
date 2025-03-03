
# Customer Feedback Analysis System

This project includes data ingestion, cleaning, model training, and a FastAPI service for real-time predictions.

### Steps to Run
1. Install dependencies: `pip install -r requirements.txt`
2. Train model: `python model/train_model.py`
3. Start the API: `uvicorn api.main:app --reload`
4. Test with: `python tests/test_api.py`

### Dataset
- Place sample data in `data/amazon_reviews_sample.csv`
- Dataset Source: [Amazon Product Reviews - Kaggle](https://www.kaggle.com/datasets/arhamrumi/amazon-product-reviews)

### Future Enhancements
- Multilingual support
- Drift detection and auto retraining
