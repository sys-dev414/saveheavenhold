# SPDX-License-Identifier: Apache-2.0
"""Local KongPub configuration and locally issued single-guest credentials."""

from guardian_tales.content.versions import DEFAULT_VERSION, app_id, cdn_path, is_kr

PLATFORM_ROUTES = ("/app-info", "/game/maintenance", "/kong/sign-in", "/kong/sign-up")


def dispatch(route, body, api_port, asset_port=18080, guest_store=None, *, version=DEFAULT_VERSION):
    if not isinstance(body, dict):
        return 400, {"Error": "LOCAL_INVALID_REQUEST"}
    if route not in PLATFORM_ROUTES:
        return 503, {"Error": "LOCAL_PLATFORM_NOT_IMPLEMENTED"}
    if route in ("/kong/sign-in", "/kong/sign-up"):
        if (
            not guest_store
            or not isinstance(body.get("AuthKind"), str)
            or not isinstance(body.get("Token"), str)
        ):
            return 400, {"Error": "LOCAL_INVALID_REQUEST"}
        return 200, {"Body": guest_store.platform_credentials()}
    if body.get("Version") != "v" + version or body.get("Market") != "googleplay":
        return 400, {"Error": "LOCAL_UNSUPPORTED_CLIENT"}
    if route == "/game/maintenance":
        if body.get("AppId") != app_id(version):
            return 400, {"Error": "LOCAL_UNSUPPORTED_APP"}
        return 200, {"Body": {"UpdateRequired": False}}
    info = body.get("SystemInfo")
    if not isinstance(info, dict) or info.get("AppId") != app_id(version):
        return 400, {"Error": "LOCAL_UNSUPPORTED_APP"}
    # Preserve the regional app-info schema while keeping URLs on loopback.
    local_web = "http://127.0.0.1:17657/local-info"
    app = {
        name: local_web
        for name in (
            "csUrl",
            "faqUrl",
            "webUrl",
            "noticeUrl",
            "summonProbUrl",
            "summonItemProbUrl",
            "openSourceLicenseUrl",
            "turntableEventProbUrl",
        )
    }
    if is_kr(version):
        language = "koKR"
        app.update(
            TermsPath="media/terms/kr/media_terms_policies_koKR.txt",
            PrivacyPolicyPath="media/terms/kr/media_terms_personal_info_koKR.txt",
            DeeplinkUrl="",
            refundPolicyUrl=local_web,
        )
    else:
        language = "enUS"
        app.update(
            TermsPath="media/terms/global/en/service_policies_enUS.txt",
            PrivacyPolicyPath="media/terms/global/en/personal_info_enUS.txt",
        )
    app.update(
        CdnAddress=f"http://127.0.0.1:{asset_port}{cdn_path(version)}",
        fundActPath=f"media/terms/console/payment_service_{language}.txt",
        ServerAddress="127.0.0.1:" + str(api_port),
        UsePrevWebView="1",
        commercialActPath=f"media/terms/console/electronic_transactions_{language}.txt",
        ForceUpdateVersion="v" + version,
        InReview=False,
        UpdateRequired=False,
    )
    return 200, {
        "Body": {
            "AppInfoData": app,
            "WhiteListed": False,
            "InReview": False,
            "UpdateRequired": False,
        }
    }
