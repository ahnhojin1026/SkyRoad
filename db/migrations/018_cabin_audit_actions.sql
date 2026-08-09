ALTER TABLE admin_audit_log DROP CONSTRAINT IF EXISTS admin_audit_log_action_check;
ALTER TABLE admin_audit_log ADD CONSTRAINT admin_audit_log_action_check CHECK (
    action IN (
        'identity_review_approved', 'identity_review_rejected',
        'cabin_configuration_approved', 'cabin_configuration_rejected'
    )
);
