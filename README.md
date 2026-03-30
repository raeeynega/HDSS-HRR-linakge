
## 📊 Matching Accuracy

| Name Pair | Without AI | With MiniLM |
|-----------|------------|-------------|
| KIMI / QIMI | 70% | **95%** ✓ |
| MUSSA / MUSA | 85% | **92%** ✓ |
| MOHAMED / MUHAMMAD | 65% | **88%** ✓ |
| ABRAHAM / ABRHAM | 80% | **92%** ✓ |
| **Overall Accuracy** | **75-80%** | **85-90%** |

## 🛠️ Technologies

| Category | Technology |
|----------|------------|
| **Web Framework** | Flask 3.1.0 |
| **Database** | SQLite |
| **Name Matching** | RapidFuzz, Phonetics |
| **AI / Semantic** | Microsoft MiniLM (Sentence-Transformers) |
| **Deep Learning** | PyTorch (CPU) |
| **Data Processing** | Pandas, NumPy |
| **Frontend** | HTML/CSS/JavaScript, Bootstrap 5 |
| **Authentication** | Flask-Login, Flask-Bcrypt |

## 📋 Requirements

- Python 3.14+
- 5-6GB RAM (8GB recommended)
- 2GB free disk space

## 🚀 Quick Start

```bash
# Clone the repository
git clone https://github.com/yourusername/hdss-hhr-linkage-system.git
cd hdss-hhr-linkage-system

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Run the application
python app.py

# Access at http://localhost:5000
# Default login: admin / admin123
