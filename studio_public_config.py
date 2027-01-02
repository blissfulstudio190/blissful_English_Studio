from flask import jsonify

import studio_app_devices as app_devices
import studio_card_invoices as card_invoices
import studio_checkout_policy as checkout_policy
import studio_contact_agent as contact_agent
import studio_contact_channels as contact_channels
import studio_slide_captions as slide_captions
import studio_push_delivery as push_delivery
import studio_settings as settings
import studio_social_providers as social_providers
import studio_site_content as site_content
import studio_speech_service as speech_service
import studio_teacher_address as teacher_address
from studio_native_push import native_push_ready
from studio_request_context import review_request


def config():
    if review_request():
        return jsonify(
            demo=False,
            test=True,
            clientKey=settings.REVIEW_CLIENT if settings.REVIEW_CHECKOUT else '',
            checkoutEnabled=settings.REVIEW_CHECKOUT,
            emailEnabled=False,
            public=False,
            policyVersion=settings.POLICY_VERSION,
            contact=settings.BUSINESS['BUSINESS_EMAIL'],
            review=True,
            business=site_content.public_business_details(),
        )
    checkout = checkout_policy.checkout_enabled()
    bank = checkout_policy.bank_enabled()
    notifications = push_delivery.notification_ready()
    push = push_delivery.push_ready()
    return jsonify(
        speechProcessingLocation=speech_service.speech_processing_location(),
        favbreadApp=app_devices.available(),
        socialProviders=social_providers.available(),
        signupPhoneVerificationRequired=settings.SIGNUP_PHONE_VERIFICATION_REQUIRED,
        guestTrialEnabled=bool((settings.GUEST_TRIAL_NO_SMS_ENABLED or settings.GUEST_TRIAL_ENABLED) and settings.PUBLIC and (not settings.STAGING) and (not settings.REVIEW_MODE)),
        guestTrialPhoneVerificationRequired=not settings.GUEST_TRIAL_NO_SMS_ENABLED,
        guestTrialSmsRecovery=settings.GUEST_TRIAL_ENABLED,
        demo=not checkout_policy.real_pass_mode(),
        test=settings.CLIENT.startswith('test_') and checkout,
        clientKey=settings.CLIENT if checkout else '',
        checkoutEnabled=checkout,
        cardRequestEnabled=checkout_policy.card_request_enabled(),
        cardInvoiceAuto=card_invoices.automatic(),
        bankTransferEnabled=bank,
        bankAutoEnabled=bank and checkout_policy.bank_auto_enabled(),
        cashReceiptEnabled=checkout_policy.cash_receipts_enabled(),
        bankAccount=settings.BANK_ACCOUNT if bank else None,
        emailEnabled=settings.MAIL_READY,
        notificationsEnabled=notifications,
        nativePushEnabled=native_push_ready(notifications),
        pushEnabled=push,
        pushPublicKey=push_delivery.VAPID_PUBLIC if push else '',
        gardenBrowsing=settings.GARDEN_BROWSING,
        public=settings.PUBLIC,
        shareOrigin=settings.BASE_URL if teacher_address.active() else '',
        policyVersion=settings.POLICY_VERSION,
        contact=contact_channels.public_contact_text(),
        kakaoChannel=bool(contact_channels.kakao_chat_url()),
        supportContact=contact_channels.receipt_contact(),
        contactAI=contact_agent.enabled(),slideNotesAI=slide_captions.enabled(),
        business=site_content.public_business_details(),
    )


def register_routes(app):
    app.get('/api/config')(config)
