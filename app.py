import os
import pandas as pd
import numpy as np
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import io
from datetime import timedelta

app = Flask(__name__)
CORS(app)

# Configuration
app.config['JWT_SECRET_KEY'] = os.environ.get('JWT_SECRET_KEY', 'dev-secret-key-for-testing')
app.config['JWT_ACCESS_TOKEN_EXPIRES'] = timedelta(hours=24)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

jwt = JWTManager(app)
users_db = {}

# ROOT ROUTE - Landing page
@app.route('/')
def home():
    return jsonify({
        'message': 'Welcome to CSV Cleaner API!',
        'status': 'running',
        'version': '1.0.0',
        'endpoints': {
            'health': '/api/health',
            'register': '/api/register (POST)',
            'login': '/api/login (POST)',
            'clean': '/api/clean (POST, requires auth)'
        }
    }), 200

# HEALTH CHECK
@app.route('/api/health')
def health_check():
    return jsonify({
        'status': 'healthy',
        'service': 'CSV Cleaner API'
    }), 200

# REGISTER USER
@app.route('/api/register', methods=['POST'])
def register():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    
    if not username or not password:
        return jsonify({'error': 'Username and password required'}), 400
    
    if username in users_db:
        return jsonify({'error': 'User already exists'}), 400
    
    users_db[username] = {
        'password': generate_password_hash(password),
        'email': data.get('email', '')
    }
    
    return jsonify({'message': 'User registered successfully'}), 201

# LOGIN USER
@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    
    if not username or not password:
        return jsonify({'error': 'Username and password required'}), 400
    
    user = users_db.get(username)
    if not user or not check_password_hash(user['password'], password):
        return jsonify({'error': 'Invalid credentials'}), 401
    
    access_token = create_access_token(identity=username)
    return jsonify({
        'access_token': access_token,
        'username': username
    }), 200

# CSV CLEANING FUNCTION
def clean_csv(df, options):
    cleaning_report = {
        'original_rows': len(df),
        'original_columns': len(df.columns),
        'actions_performed': []
    }
    
    # Remove duplicates
    if options.get('remove_duplicates', True):
        before = len(df)
        df = df.drop_duplicates()
        removed = before - len(df)
        if removed > 0:
            cleaning_report['actions_performed'].append(f'Removed {removed} duplicate rows')
    
    # Handle missing values
    if options.get('handle_missing', True):
        before = len(df)
        df = df.dropna()
        removed = before - len(df)
        if removed > 0:
            cleaning_report['actions_performed'].append(f'Dropped {removed} rows with missing values')
    
    # Strip whitespace
    if options.get('strip_whitespace', True):
        string_cols = df.select_dtypes(include=['object']).columns
        for col in string_cols:
            df[col] = df[col].str.strip()
        if len(string_cols) > 0:
            cleaning_report['actions_performed'].append(f'Stripped whitespace from {len(string_cols)} columns')
    
    # Standardize column names
    if options.get('standardize_columns', True):
        df.columns = df.columns.str.strip().str.lower().str.replace(' ', '_')
        cleaning_report['actions_performed'].append('Standardized column names')
    
    cleaning_report['final_rows'] = len(df)
    cleaning_report['final_columns'] = len(df.columns)
    
    return df, cleaning_report

# CLEAN CSV ENDPOINT
@app.route('/api/clean', methods=['POST'])
@jwt_required()
def clean_file():
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    
    file = request.files['file']
    
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    options = {
        'remove_duplicates': True,
        'handle_missing': True,
        'strip_whitespace': True,
        'standardize_columns': True
    }
    
    try:
        df = pd.read_csv(file)
        cleaned_df, report = clean_csv(df, options)
        
        output = io.BytesIO()
        cleaned_df.to_csv(output, index=False)
        output.seek(0)
        
        return send_file(
            output,
            mimetype='text/csv',
            as_attachment=True,
            download_name=f'cleaned_{secure_filename(file.filename)}'
        )
    except Exception as e:
        return jsonify({'error': f'Error cleaning file: {str(e)}'}), 500

# UPLOAD AND ANALYZE
@app.route('/api/upload', methods=['POST'])
@jwt_required()
def upload_file():
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    
    file = request.files['file']
    
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    try:
        df = pd.read_csv(file)
        
        info = {
            'filename': secure_filename(file.filename),
            'rows': len(df),
            'columns': len(df.columns),
            'column_names': df.columns.tolist(),
            'missing_values': df.isnull().sum().to_dict(),
            'duplicate_rows': int(df.duplicated().sum())
        }
        
        return jsonify(info), 200
    
    except Exception as e:
        return jsonify({'error': f'Error processing file: {str(e)}'}), 500

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    print(f"Starting server on port {port}...")
    app.run(host='0.0.0.0', port=port, debug=True)