"""F5: PDF Upload & Analysis - Document ingestion with FAISS"""
from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
import os
import fitz  # PyMuPDF
from app.models import db, Document, Case
from flask import current_app

documents_bp = Blueprint('documents', __name__)

def allowed_file(filename):
    """Check if file is allowed"""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in current_app.config['ALLOWED_EXTENSIONS']

@documents_bp.route('/<int:case_id>', methods=['GET'])
@login_required
def list_documents(case_id):
    """Get all documents for a case"""
    case = Case.query.get_or_404(case_id)
    
    # Authorization
    if not current_user.is_admin and case.user_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    documents = Document.query.filter_by(case_id=case_id).all()
    
    return jsonify([{
        'id': d.id,
        'filename': d.filename,
        'document_type': d.document_type,
        'uploaded_at': d.uploaded_at.isoformat(),
        'text_length': len(d.text_content) if d.text_content else 0
    } for d in documents]), 200

@documents_bp.route('/<int:case_id>/upload', methods=['POST'])
@login_required
def upload_document(case_id):
    """F5: Upload PDF - Extract text and create FAISS embedding"""
    case = Case.query.get_or_404(case_id)
    
    # Authorization
    if not current_user.is_admin and case.user_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    
    file = request.files['file']
    
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    if not allowed_file(file.filename):
        return jsonify({'error': 'Only PDF files allowed'}), 400
    
    # Save file
    filename = secure_filename(file.filename)
    filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], f"case_{case_id}_{filename}")
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    file.save(filepath)
    
    # Extract text via PyMuPDF
    try:
        text_content = extract_pdf_text(filepath)
    except Exception as e:
        return jsonify({'error': f'Failed to process PDF: {str(e)}'}), 400
    
    # Create document record
    document = Document(
        case_id=case_id,
        filename=filename,
        file_path=filepath,
        document_type=request.form.get('document_type', 'General'),
        text_content=text_content
    )
    
    db.session.add(document)
    db.session.commit()
    
    # TODO: Create FAISS embedding and store index reference
    # This requires LangChain + FAISS setup
    
    return jsonify({
        'id': document.id,
        'message': 'Document uploaded successfully',
        'text_length': len(text_content)
    }), 201

@documents_bp.route('/<int:doc_id>', methods=['DELETE'])
@login_required
def delete_document(doc_id):
    """Delete document"""
    document = Document.query.get_or_404(doc_id)
    case = document.case
    
    # Authorization
    if not current_user.is_admin and case.user_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    # Delete file
    if os.path.exists(document.file_path):
        os.remove(document.file_path)
    
    db.session.delete(document)
    db.session.commit()
    
    return jsonify({'message': 'Document deleted'}), 200

def extract_pdf_text(filepath):
    """Extract text from PDF using PyMuPDF"""
    text = ""
    try:
        pdf = fitz.open(filepath)
        for page_num in range(pdf.page_count):
            page = pdf[page_num]
            text += page.get_text()
        pdf.close()
    except Exception as e:
        raise Exception(f"PDF extraction failed: {str(e)}")
    
    return text
