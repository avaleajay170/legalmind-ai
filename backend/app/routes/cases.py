"""F3: Case Command Center - Case CRUD operations"""
from flask import Blueprint, request, jsonify, render_template
from flask_login import login_required, current_user
from app.models import db, Case, Deadline
from app.utils.risk_calculator import RiskCalculator
from datetime import datetime

cases_bp = Blueprint('cases', __name__)

@cases_bp.route('/dashboard', methods=['GET'])
@login_required
def dashboard():
    """F3: Case Command Center - Display all cases"""
    page = request.args.get('page', 1, type=int)
    
    if current_user.is_admin:
        cases = Case.query.paginate(page=page, per_page=10)
    else:
        cases = Case.query.filter_by(user_id=current_user.id).paginate(page=page, per_page=10)
    
    return render_template('cases/dashboard.html', cases=cases.items, pagination=cases)

@cases_bp.route('/', methods=['GET'])
@login_required
def list_cases():
    """API: Get all cases (JSON)"""
    if current_user.is_admin:
        cases = Case.query.all()
    else:
        cases = Case.query.filter_by(user_id=current_user.id).all()
    
    return jsonify([{
        'id': c.id,
        'case_number': c.case_number,
        'client_name': c.client_name,
        'case_type': c.case_type,
        'status': c.status,
        'risk_score': c.risk_score,
        'created_at': c.created_at.isoformat(),
        'next_deadline': _get_next_deadline(c.id)
    } for c in cases]), 200

@cases_bp.route('/', methods=['POST'])
@login_required
def create_case():
    """F3: Create new case"""
    data = request.get_json()
    
    required_fields = ['case_number', 'client_name', 'case_type']
    if not all(field in data for field in required_fields):
        return jsonify({'error': 'Missing required fields'}), 400
    
    # Check duplicate case number
    if Case.query.filter_by(case_number=data['case_number']).first():
        return jsonify({'error': 'Case number already exists'}), 400
    
    case = Case(
        user_id=current_user.id,
        case_number=data['case_number'],
        client_name=data['client_name'],
        case_type=data['case_type'],
        description=data.get('description', ''),
        status=data.get('status', 'Open')
    )
    
    db.session.add(case)
    db.session.commit()
    
    return jsonify({
        'id': case.id,
        'message': 'Case created successfully'
    }), 201

@cases_bp.route('/<int:case_id>', methods=['GET'])
@login_required
def get_case(case_id):
    """F3: View case details"""
    case = Case.query.get_or_404(case_id)
    
    # Authorization check
    if not current_user.is_admin and case.user_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    return render_template('cases/detail.html', case=case)

@cases_bp.route('/<int:case_id>', methods=['PUT'])
@login_required
def update_case(case_id):
    """F3: Update case"""
    case = Case.query.get_or_404(case_id)
    
    # Authorization check
    if not current_user.is_admin and case.user_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    data = request.get_json()
    
    case.client_name = data.get('client_name', case.client_name)
    case.case_type = data.get('case_type', case.case_type)
    case.description = data.get('description', case.description)
    case.status = data.get('status', case.status)
    case.updated_at = datetime.utcnow()
    
    db.session.commit()
    
    return jsonify({'message': 'Case updated successfully'}), 200

@cases_bp.route('/<int:case_id>', methods=['DELETE'])
@login_required
def delete_case(case_id):
    """F3: Archive case"""
    case = Case.query.get_or_404(case_id)
    
    # Authorization check
    if not current_user.is_admin and case.user_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    case.status = 'Archived'
    db.session.commit()
    
    return jsonify({'message': 'Case archived successfully'}), 200

def _get_next_deadline(case_id):
    """Helper: Get nearest upcoming deadline"""
    deadline = Deadline.query.filter(
        Deadline.case_id == case_id,
        Deadline.is_completed == False
    ).order_by(Deadline.due_date).first()
    
    return deadline.due_date.isoformat() if deadline else None
