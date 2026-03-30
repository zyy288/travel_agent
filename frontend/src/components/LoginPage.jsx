import React, { useState } from 'react'
import './LoginPage.css'

// 翻译文本
const translations = {
  zh: {
    title: '旅行助手',
    subtitle: '智能旅行规划',
    loginTab: '登录',
    registerTab: '注册',
    username: '用户名',
    password: '密码',
    confirmPassword: '确认密码',
    loginButton: '登录',
    registerButton: '注册',
    noAccount: '还没有账号？',
    hasAccount: '已有账号？',
    loginSuccess: '登录成功',
    registerSuccess: '注册成功',
    loginFailed: '登录失败',
    registerFailed: '注册失败',
    passwordMismatch: '两次密码不一致',
    usernameRequired: '请输入用户名',
    passwordRequired: '请输入密码',
  },
  en: {
    title: 'Travel Agent',
    subtitle: 'Intelligent Travel Planning',
    loginTab: 'Login',
    registerTab: 'Register',
    username: 'Username',
    password: 'Password',
    confirmPassword: 'Confirm Password',
    loginButton: 'Login',
    registerButton: 'Register',
    noAccount: "Don't have an account?",
    hasAccount: 'Already have an account?',
    loginSuccess: 'Login successful',
    registerSuccess: 'Registration successful',
    loginFailed: 'Login failed',
    registerFailed: 'Registration failed',
    passwordMismatch: 'Passwords do not match',
    usernameRequired: 'Please enter username',
    passwordRequired: 'Please enter password',
  },
}

function LoginPage({ language = 'zh', onLogin, onSwitchToForm, onLanguageChange }) {
  const [isLogin, setIsLogin] = useState(true)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const t = translations[language] || translations.zh

  const handleLanguageToggle = () => {
    const newLang = language === 'zh' ? 'en' : 'zh'
    if (onLanguageChange) {
      onLanguageChange(newLang)
    }
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')

    if (!username || !password) {
      setError(t.usernameRequired)
      return
    }

    if (!isLogin && password !== confirmPassword) {
      setError(t.passwordMismatch)
      return
    }

    setLoading(true)

    try {
      const endpoint = isLogin ? '/api/auth/login' : '/api/auth/register'
      const response = await fetch(endpoint, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ username, password }),
      })

      const data = await response.json()

      if (data.success) {
        // 保存登录信息到 localStorage
        localStorage.setItem('travel_user_id', data.user_id || '')
        localStorage.setItem('travel_username', data.username || username)
        localStorage.setItem('travel_token', data.token || '')

        // 调用父组件的登录处理函数
        if (onLogin) {
          onLogin({
            user_id: data.user_id,
            username: data.username,
            token: data.token
          })
        }
      } else {
        setError(data.message || (isLogin ? t.loginFailed : t.registerFailed))
      }
    } catch (err) {
      setError(isLogin ? t.loginFailed : t.registerFailed)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="login-page">
      <div className="login-container">
        {/* 语言切换按钮 */}
        <div className="language-toggle">
          <button onClick={handleLanguageToggle}>
            {language === 'zh' ? 'EN' : '中文'}
          </button>
        </div>

        <div className="login-header">
          <h1>{t.title}</h1>
          <p>{t.subtitle}</p>
        </div>

        <div className="login-tabs">
          <button
            className={`tab ${isLogin ? 'active' : ''}`}
            onClick={() => setIsLogin(true)}
          >
            {t.loginTab}
          </button>
          <button
            className={`tab ${!isLogin ? 'active' : ''}`}
            onClick={() => setIsLogin(false)}
          >
            {t.registerTab}
          </button>
        </div>

        <form onSubmit={handleSubmit} className="login-form">
          <div className="form-group">
            <label>{t.username}</label>
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder={t.username}
            />
          </div>

          <div className="form-group">
            <label>{t.password}</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={t.password}
            />
          </div>

          {!isLogin && (
            <div className="form-group">
              <label>{t.confirmPassword}</label>
              <input
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder={t.confirmPassword}
              />
            </div>
          )}

          {error && <div className="error-message">{error}</div>}

          <button type="submit" className="submit-button" disabled={loading}>
            {loading ? '...' : (isLogin ? t.loginButton : t.registerButton)}
          </button>
        </form>

        <div className="login-footer">
          <span>
            {isLogin ? t.noAccount : t.hasAccount}
          </span>
          <button
            className="link-button"
            onClick={() => {
              setIsLogin(!isLogin)
              setError('')
            }}
          >
            {isLogin ? t.registerTab : t.loginTab}
          </button>
        </div>

        {/* 跳过登录按钮 */}
        <div className="skip-login">
          <button onClick={onSwitchToForm}>
            {language === 'zh' ? '跳过登录，直接使用' : 'Skip, use directly'}
          </button>
        </div>
      </div>
    </div>
  )
}

export default LoginPage