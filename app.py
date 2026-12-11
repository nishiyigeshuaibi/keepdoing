import csv
import io
import re
import sqlite3
from datetime import date
from functools import wraps

from flask import (
    Flask,
    Response,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

import db

app = Flask(__name__)
app.secret_key = "keepdoing-local-secret-key-change-in-prod"

db.init_db()

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,24}$")


@app.before_request
def load_logged_in_user():
    user_id = session.get("user_id")
    if user_id is None:
        g.user = None
    else:
        user = db.get_user_by_id(user_id)
        if user is None or not user["is_active"]:
            session.clear()
            g.user = None
        else:
            g.user = user


@app.context_processor
def inject_globals():
    today = date.today()
    return {
        "today_iso": today.isoformat(),
        "today_cn": f"{today.year}年{today.month}月{today.day}日",
        "current_user": g.user,
        "global_settings": g.user or {},
    }


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            if request.path.startswith("/api/"):
                return jsonify({"ok": False, "error": "请先登录"}), 401
            return redirect(url_for("login", next=request.full_path))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            if request.path.startswith("/api/"):
                return jsonify({"ok": False, "error": "请先登录"}), 401
            return redirect(url_for("login", next=request.full_path))
        if g.user["role"] != "admin":
            if request.path.startswith("/api/"):
                return jsonify({"ok": False, "error": "需要管理员权限"}), 403
            flash("您没有权限访问用户管理模块。", "error")
            return redirect(url_for("index"))
        return view(*args, **kwargs)

    return wrapped


def _parse_float(value: str | None, name: str, min_val: float, max_val: float) -> float:
    try:
        num = float(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f"{name}必须是有效数字")
    if num < min_val or num > max_val:
        raise ValueError(f"{name}必须在 {min_val} 到 {max_val} 之间")
    return num


def _parse_optional_float(
    value: str | None, name: str, min_val: float, max_val: float
) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    return _parse_float(value, name, min_val, max_val)


def _validate_date(date_str: str | None) -> str:
    if not date_str or not str(date_str).strip():
        return date.today().isoformat()
    try:
        parsed = date.fromisoformat(str(date_str).strip())
        return parsed.isoformat()
    except ValueError:
        raise ValueError("日期格式无效，应为 YYYY-MM-DD")


def _validate_username(username: str | None) -> str:
    val = (username or "").strip()
    if not USERNAME_RE.match(val):
        raise ValueError("用户名需为 3–24 位字母、数字或下划线")
    return val


def _validate_password(password: str | None) -> str:
    val = password or ""
    if len(val) < 6 or len(val) > 64:
        raise ValueError("密码长度需在 6–64 位之间")
    return val


@app.route("/favicon.ico")
def favicon():
    return send_from_directory(
        app.static_folder, "favicon.ico", mimetype="image/vnd.microsoft.icon"
    )


# -------------------------
# Auth Routes
# -------------------------


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(url_for("index"))

    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        user, error = db.authenticate_user(username, password)
        if error:
            flash(error, "error")
            return render_template("auth_login.html", username=username)

        session.clear()
        session["user_id"] = user["id"]
        flash(f"欢迎回来，{user['nickname']}！", "success")

        next_url = request.args.get("next") or request.form.get("next") or ""
        if next_url.startswith("/") and not next_url.startswith("//"):
            return redirect(next_url)
        return redirect(url_for("index"))

    return render_template("auth_login.html", username="")


@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user is not None:
        return redirect(url_for("index"))

    form_data = {}
    if request.method == "POST":
        form_data = {
            "username": (request.form.get("username") or "").strip(),
            "nickname": (request.form.get("nickname") or "").strip(),
            "height_cm": request.form.get("height_cm") or "170",
            "start_weight": request.form.get("start_weight") or "70",
            "target_weight": request.form.get("target_weight") or "65",
        }
        try:
            username = _validate_username(form_data["username"])
            password = _validate_password(request.form.get("password"))
            confirm = request.form.get("confirm_password") or ""
            if password != confirm:
                raise ValueError("两次输入的密码不一致")

            if db.get_user_by_username(username):
                raise ValueError("该用户名已被注册，请换一个")

            height_cm = _parse_float(form_data["height_cm"], "身高", 100.0, 250.0)
            start_weight = _parse_float(form_data["start_weight"], "当前/初始体重", 20.0, 300.0)
            target_weight = _parse_float(form_data["target_weight"], "目标体重", 20.0, 300.0)

            user = db.create_user(
                username=username,
                password=password,
                nickname=form_data["nickname"] or username,
                role="user",
                height_cm=height_cm,
                start_weight=start_weight,
                target_weight=target_weight,
            )
            session.clear()
            session["user_id"] = user["id"]
            flash("注册成功！欢迎加入 KeepDoing。", "success")
            return redirect(url_for("index"))
        except ValueError as exc:
            flash(str(exc), "error")
        except sqlite3.IntegrityError:
            flash("该用户名已被注册，请换一个", "error")

    return render_template("auth_register.html", form_data=form_data)


@app.route("/logout", methods=["GET", "POST"])
def logout():
    session.clear()
    flash("您已安全退出登录。", "success")
    return redirect(url_for("login"))


# -------------------------
# User Page Routes
# -------------------------


@app.route("/")
@login_required
def index():
    summary = db.get_dashboard_summary(g.user["id"])
    trend = db.get_trend_data(g.user["id"], "week")
    return render_template(
        "index.html",
        active_page="home",
        summary=summary,
        initial_trend=trend,
    )


@app.route("/record", methods=["GET", "POST"])
@login_required
def record():
    if request.method == "POST":
        try:
            rec_date = _validate_date(request.form.get("record_date"))
            weight = _parse_float(request.form.get("weight"), "体重", 20.0, 300.0)
            body_fat = _parse_optional_float(
                request.form.get("body_fat"), "体脂率", 3.0, 70.0
            )
            note = request.form.get("note", "")
            db.upsert_record(g.user["id"], rec_date, weight, body_fat, note)
            flash(f"已保存 {rec_date} 的体重记录：{weight:.1f} kg", "success")
            return redirect(url_for("record"))
        except ValueError as exc:
            flash(str(exc), "error")

    summary = db.get_dashboard_summary(g.user["id"])
    return render_template(
        "record.html",
        active_page="record",
        summary=summary,
    )


@app.route("/history")
@login_required
def history():
    q = (request.args.get("q") or "").strip().lower()
    summary = db.get_dashboard_summary(g.user["id"])
    records = summary["all_records"]
    if q:
        records = [
            r
            for r in records
            if q in r["record_date"].lower()
            or q in r["display_date"].lower()
            or q in (r["note"] or "").lower()
            or q in str(r["weight"])
        ]
    return render_template(
        "history.html",
        active_page="history",
        summary=summary,
        records=records,
        query=q,
    )


@app.route("/analysis")
@login_required
def analysis():
    summary = db.get_dashboard_summary(g.user["id"])
    trend = db.get_trend_data(g.user["id"], "month")
    return render_template(
        "analysis.html",
        active_page="analysis",
        summary=summary,
        initial_trend=trend,
    )


@app.route("/goal", methods=["GET", "POST"])
@login_required
def goal():
    if request.method == "POST":
        try:
            start_weight = _parse_float(
                request.form.get("start_weight"), "初始体重", 20.0, 300.0
            )
            target_weight = _parse_float(
                request.form.get("target_weight"), "目标体重", 20.0, 300.0
            )
            height_cm = _parse_float(
                request.form.get("height_cm"), "身高", 100.0, 250.0
            )
            target_date_raw = (request.form.get("target_date") or "").strip()
            target_date = _validate_date(target_date_raw) if target_date_raw else ""

            db.update_user_profile(
                g.user["id"],
                {
                    "start_weight": round(start_weight, 1),
                    "target_weight": round(target_weight, 1),
                    "height_cm": round(height_cm, 1),
                    "target_date": target_date,
                },
            )
            flash("目标设置已更新！", "success")
            return redirect(url_for("goal"))
        except ValueError as exc:
            flash(str(exc), "error")

    summary = db.get_dashboard_summary(g.user["id"])
    return render_template(
        "goal.html",
        active_page="goal",
        summary=summary,
    )


@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    if request.method == "POST":
        action = request.form.get("action", "profile")
        if action == "profile":
            nickname = (request.form.get("nickname") or "").strip() or g.user["username"]
            avatar = (request.form.get("avatar") or "👤").strip()[:4]
            slogan = (request.form.get("slogan") or "").strip() or "每天记录体重，向更健康的自己迈进！"
            db.update_user_profile(
                g.user["id"],
                {
                    "nickname": nickname[:30],
                    "avatar": avatar,
                    "slogan": slogan[:80],
                },
            )
            flash("个人设置已保存！", "success")
        elif action == "password":
            old_pw = request.form.get("old_password") or ""
            new_pw = request.form.get("new_password") or ""
            confirm_pw = request.form.get("confirm_password") or ""
            if not check_password_hash(g.user["password_hash"], old_pw):
                flash("当前密码不正确", "error")
            else:
                try:
                    _validate_password(new_pw)
                    if new_pw != confirm_pw:
                        raise ValueError("两次输入的新密码不一致")
                    db.update_user_password(g.user["id"], new_pw)
                    flash("密码修改成功！", "success")
                except ValueError as exc:
                    flash(str(exc), "error")
        elif action == "reset_demo":
            db.reset_demo_data(g.user["id"])
            flash("已恢复 28 天示例数据！", "success")
        elif action == "clear_all":
            db.clear_all_records(g.user["id"])
            flash("已清空当前账号的所有体重记录。", "success")
        return redirect(url_for("settings"))

    summary = db.get_dashboard_summary(g.user["id"])
    return render_template(
        "settings.html",
        active_page="settings",
        summary=summary,
    )


# -------------------------
# Admin User Management Routes
# -------------------------


@app.route("/admin/users")
@admin_required
def admin_users():
    q = (request.args.get("q") or "").strip()
    role_filter = (request.args.get("role") or "").strip()
    status_filter = (request.args.get("status") or "").strip()

    users = db.list_all_users_with_stats(
        query=q, role_filter=role_filter, status_filter=status_filter
    )
    overview = db.get_admin_overview_stats()
    return render_template(
        "admin_users.html",
        active_page="admin_users",
        users=users,
        overview=overview,
        query=q,
        role_filter=role_filter,
        status_filter=status_filter,
    )


@app.route("/api/admin/users", methods=["POST"])
@admin_required
def api_admin_create_user():
    data = request.get_json(silent=True) or {}
    try:
        username = _validate_username(data.get("username"))
        password = _validate_password(data.get("password"))
        nickname = (data.get("nickname") or "").strip() or username
        role = "admin" if data.get("role") == "admin" else "user"
        if db.get_user_by_username(username):
            return jsonify({"ok": False, "error": "用户名已存在"}), 409

        user = db.create_user(
            username=username,
            password=password,
            nickname=nickname,
            role=role,
        )
        return jsonify({"ok": True, "user": {"id": user["id"], "username": user["username"]}}), 201
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except sqlite3.IntegrityError:
        return jsonify({"ok": False, "error": "用户名已存在"}), 409


@app.route("/api/admin/users/<int:target_id>", methods=["PUT", "DELETE"])
@admin_required
def api_admin_manage_user(target_id: int):
    target = db.get_user_by_id(target_id)
    if not target:
        return jsonify({"ok": False, "error": "用户不存在"}), 404

    if request.method == "DELETE":
        if target_id == g.user["id"]:
            return jsonify({"ok": False, "error": "不能删除当前登录的管理员账号"}), 400
        if target["role"] == "admin" and target["is_active"] == 1 and db.count_active_admins() <= 1:
            return jsonify({"ok": False, "error": "系统至少需要保留一名启用中的管理员"}), 400
        db.admin_delete_user(target_id)
        return jsonify({"ok": True})

    data = request.get_json(silent=True) or {}
    nickname = data.get("nickname")
    role = data.get("role") if data.get("role") in ("admin", "user") else target["role"]
    is_active_raw = data.get("is_active")
    is_active = (
        int(bool(is_active_raw)) if is_active_raw is not None else target["is_active"]
    )
    new_password = (data.get("new_password") or "").strip()

    if target_id == g.user["id"]:
        if is_active == 0:
            return jsonify({"ok": False, "error": "不能禁用当前登录的管理员账号"}), 400
        if role != "admin":
            return jsonify({"ok": False, "error": "不能降级当前登录的管理员角色"}), 400

    # Prevent removing the last active admin
    was_active_admin = target["role"] == "admin" and target["is_active"] == 1
    will_be_active_admin = role == "admin" and is_active == 1
    if was_active_admin and not will_be_active_admin and db.count_active_admins() <= 1:
        return jsonify({"ok": False, "error": "系统至少需要保留一名启用中的管理员"}), 400

    if new_password:
        try:
            _validate_password(new_password)
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400

    updated = db.admin_update_user(
        target_id,
        nickname=nickname,
        role=role,
        is_active=is_active,
        new_password=new_password or None,
    )
    return jsonify({"ok": True, "user": {"id": updated["id"], "role": updated["role"], "is_active": updated["is_active"]}})


# -------------------------
# User JSON & Export APIs
# -------------------------


@app.route("/api/trend")
@login_required
def api_trend():
    range_key = request.args.get("range", "week")
    return jsonify(db.get_trend_data(g.user["id"], range_key))


@app.route("/api/dashboard")
@login_required
def api_dashboard():
    summary = db.get_dashboard_summary(g.user["id"])
    payload = {k: v for k, v in summary.items() if k not in ("all_records", "settings")}
    return jsonify(payload)


@app.route("/api/records", methods=["GET", "POST"])
@login_required
def api_records():
    if request.method == "GET":
        return jsonify(
            db.get_records_with_changes(
                g.user["id"], float(g.user.get("height_cm", 170.0))
            )
        )

    data = request.get_json(silent=True) or request.form
    try:
        rec_date = _validate_date(data.get("record_date"))
        weight = _parse_float(data.get("weight"), "体重", 20.0, 300.0)
        body_fat = _parse_optional_float(data.get("body_fat"), "体脂率", 3.0, 70.0)
        note = data.get("note", "")
        saved = db.upsert_record(g.user["id"], rec_date, weight, body_fat, note)
        return jsonify({"ok": True, "record": saved}), 201
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


@app.route("/api/records/<int:record_id>", methods=["PUT", "DELETE"])
@login_required
def api_record_item(record_id: int):
    if request.method == "DELETE":
        deleted = db.delete_record(g.user["id"], record_id)
        if not deleted:
            return jsonify({"ok": False, "error": "记录不存在"}), 404
        return jsonify({"ok": True})

    data = request.get_json(silent=True) or {}
    try:
        rec_date = _validate_date(data.get("record_date"))
        weight = _parse_float(data.get("weight"), "体重", 20.0, 300.0)
        body_fat = _parse_optional_float(data.get("body_fat"), "体脂率", 3.0, 70.0)
        note = data.get("note", "")
        updated = db.update_record_by_id(
            g.user["id"], record_id, rec_date, weight, body_fat, note
        )
        if not updated:
            return jsonify({"ok": False, "error": "记录不存在"}), 404
        return jsonify({"ok": True, "record": updated})
    except sqlite3.IntegrityError:
        return jsonify({"ok": False, "error": "该日期已有其他记录，请直接编辑该日期的记录"}), 409
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


@app.route("/api/export.csv")
@login_required
def api_export_csv():
    records = db.get_records_with_changes(
        g.user["id"], float(g.user.get("height_cm", 170.0))
    )

    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output)
    writer.writerow(["日期", "体重(kg)", "较上次变化(kg)", "BMI", "体脂率(%)", "备注"])
    for r in records:
        writer.writerow(
            [
                f"\t{r['record_date']}",
                f"{r['weight']:.1f}",
                "" if r["delta"] is None else f"{r['delta']:+.1f}",
                f"{r['bmi']:.1f}",
                "" if r["body_fat"] is None else f"{r['body_fat']:.1f}",
                r["note"] or "",
            ]
        )

    return Response(
        output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename=keepdoing_{g.user['username']}_records.csv"
        },
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
