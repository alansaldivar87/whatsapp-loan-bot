# Configure a business sender

Use the console provider for the personal-lending demo. For other eligible WhatsApp Business use cases, the operator needs control of the business account, sender number, and HTTPS endpoint. Review the relevant messaging policy before connecting a number. [WhatsApp Business Messaging Policy](https://business.whatsapp.com/policy)

1. In the Meta app's WhatsApp setup, select the correct WhatsApp Business account and add the number you control. Complete verification privately and store any registration PIN in your password manager.
2. Configure billing in the account dashboard if required. Only the account owner should enter payment details.
3. Put the sender ID, account ID, access token, app secret, and webhook verification token in the deployment's private settings. Never paste these into a public support request.
4. Subscribe the app to the account and configure the public HTTPS callback for `/webhook`. Verify the GET handshake and signed POST handling.
5. Submit the four utility templates in the installation's reply language and review their approval status. A new language variant needs its own approval.
6. Test with a consenting, explicitly selected recipient for an eligible use case. A successful Graph request means the provider accepted the request. Check the delivery status separately.

For a change of sender, record the old settings privately so you can restore them if verification fails. Keep a database backup and verify `/health` after restarting the service. [Deployment guide](DEPLOY.md)
