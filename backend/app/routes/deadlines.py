"""F4: Deadline Tracker - Calendar and alert management"""
from flask import Blueprint, request, jsonify, render_template
from flask_login import login_required, current_user
from app.models import db, Deadline, Case
from datetime import datetime, timedelta

deadlines_bp = Blueprint('deadlines', __name__)

@deadlines_bp.route('/', methods=['GET'])
@deadlines_bp.route('/calendar', methods=['GET'])
@login_required
def view_calendar():
    """F4: Deadline Tracker - Calendar view"""
    if current_user.is_admin:
        deadlines = Deadline.query.filter_by(is_completed=False).all()
    else:
        # Get deadline for user's cases only
        user_cases = Case.query.filter_by(user_id=current_user.id).all()
        case_ids = [c.id for c in user_cases]
        deadlines = Deadline.query.filter(
            Deadline.case_id.in_(case_ids),
            Deadline.is_completed == False
        ).all()
    
    return render_template('deadlines/calendar.html', deadlines=deadlines)

@deadlines_bp.route('/alerts', methods=['GET'])
@login_required
def get_alerts():
    """F4: Get 7-day alert list with color coding"""
    if current_user.is_admin:
        deadlines = Deadline.query.filter_by(is_completed=False).all()
    else:
        user_cases = Case.query.filter_by(user_id=current_user.id).all()
        case_ids = [c.id for c in user_cases]
        deadlines = Deadline.query.filter(
            Deadline.case_id.in_(case_ids),
            Deadline.is_completed == False
        ).all()
    
    # Filter to next 7 days + overdue
    now = datetime.utcnow()
    week_from_now = now + timedelta(days=7)
    
    alerts = []
    for deadline in deadlines:
        if deadline.due_date <= week_from_now:
            alerts.append({
                'id': deadline.id,
                'title': deadline.title,
                'case_number': deadline.case.case_number,
                'due_date': deadline.due_date.isoformat(),
                'color': deadline.status_color(),
                'priority': deadline.priority,
                'days_until': (deadline.due_date - now).days
            })
    
    # Sort by due date
    alerts.sort(key=lambda x: x['due_date'])
    
    return jsonify(alerts), 200

@deadlines_bp.route('/', methods=['POST'])
@login_required
def create_deadline():
    """Add deadline to case"""
    data = request.get_json()
    case_id = data.get('case_id')
    
    case = Case.query.get_or_404(case_id)
    
    # Authorization
    if not current_user.is_admin and case.user_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        due_date = datetime.fromisoformat(data.get('due_date'))
    except:
        return jsonify({'error': 'Invalid date format'}), 400
    
    deadline = Deadline(
        case_id=case_id,
        title=data.get('title', ''),
        due_date=due_date,
        deadline_type=data.get('deadline_type', 'Court Date'),
        priority=data.get('priority', 'medium')
    )
    
    db.session.add(deadline)
    db.session.commit()
    
    return jsonify({
        'id': deadline.id,
        'message': 'Deadline created',
        'color': deadline.status_color()
    }), 201

@deadlines_bp.route('/<int:deadline_id>', methods=['PUT'])
@login_required
def update_deadline(deadline_id):
    """Update deadline"""
    deadline = Deadline.query.get_or_404(deadline_id)
    case = deadline.case
    
    # Authorization
    if not current_user.is_admin and case.user_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    data = request.get_json()
    
    if 'due_date' in data:
        try:
            deadline.due_date = datetime.fromisoformat(data['due_date'])
        except:
            return jsonify({'error': 'Invalid date format'}), 400
    
    if 'is_completed' in data:
        deadline.is_completed = data['is_completed']
    
    deadline.title = data.get('title', deadline.title)
    deadline.priority = data.get('priority', deadline.priority)
    
    db.session.commit()
    
    return jsonify({'message': 'Deadline updated'}), 200

@deadlines_bp.route('/<int:deadline_id>', methods=['DELETE'])
@login_required
def delete_deadline(deadline_id):
    """Delete deadline"""
    deadline = Deadline.query.get_or_404(deadline_id)
    case = deadline.case
    
    # Authorization
    if not current_user.is_admin and case.user_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    db.session.delete(deadline)
    db.session.commit()
    
    return jsonify({'message': 'Deadline deleted'}), 200
