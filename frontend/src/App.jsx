import React, { useState, useEffect, useCallback } from 'react'
import TravelForm from './components/TravelForm'
import ItineraryPage from './components/ItineraryPage'
import LoginPage from './components/LoginPage'
import './App.css'

function App() {
  const [currentPage, setCurrentPage] = useState('login')  // 默认显示登录页
  const [formData, setFormData] = useState(null)
  const [sessionId, setSessionId] = useState(null)
  const [user, setUser] = useState(null)  // 登录用户信息
  const [userPreferences, setUserPreferences] = useState(null)  // 用户偏好
  const [language, setLanguage] = useState(() => {
    // 检测浏览器语言
    const browserLang = navigator.language || navigator.userLanguage
    return browserLang.startsWith('en') ? 'en' : 'zh'
  })

  // 组件加载时恢复状态
  useEffect(() => {
    // 恢复 session_id
    const savedSessionId = localStorage.getItem('travel_session_id')
    if (savedSessionId) {
      setSessionId(savedSessionId)
    }

    // 恢复登录用户
    const savedUserId = localStorage.getItem('travel_user_id')
    const savedUsername = localStorage.getItem('travel_username')
    const savedToken = localStorage.getItem('travel_token')

    if (savedUserId && savedToken) {
      setUser({
        user_id: savedUserId,
        username: savedUsername,
        token: savedToken
      })
      // 登录用户直接显示表单页
      setCurrentPage('form')
      // 加载用户偏好
      loadUserPreferences(savedUserId)
    }
  }, [])

  // 加载用户偏好
  const loadUserPreferences = async (userId) => {
    try {
      const response = await fetch(`/api/auth/preferences?user_id=${userId}`)
      const data = await response.json()
      if (data.success && data.preferences) {
        setUserPreferences(data.preferences)
      }
    } catch (err) {
      console.error('加载用户偏好失败:', err)
    }
  }

  // 处理登录
  const handleLogin = useCallback((userData) => {
    setUser(userData)
    // 直接跳转，偏好加载在后台进行
    setCurrentPage('form')
    // 异步加载用户偏好
    if (userData.user_id) {
      fetch(`/api/auth/preferences?user_id=${userData.user_id}`)
        .then(res => res.json())
        .then(data => {
          if (data.success && data.preferences) {
            setUserPreferences(data.preferences)
          }
        })
        .catch(err => console.error('加载用户偏好失败:', err))
    }
  }, [])

  // 处理登出
  const handleLogout = useCallback(() => {
    localStorage.removeItem('travel_user_id')
    localStorage.removeItem('travel_username')
    localStorage.removeItem('travel_token')
    setUser(null)
    setUserPreferences(null)
    setCurrentPage('login')
  }, [])

  // 保存 session_id 到 localStorage
  const saveSessionId = useCallback((newSessionId) => {
    setSessionId(newSessionId)
    localStorage.setItem('travel_session_id', newSessionId)
  }, [])

  const handleFormSubmit = (data) => {
    setFormData(data)
    setCurrentPage('itinerary')
  }

  const handleNewRequest = () => {
    setFormData(null)
    setCurrentPage('form')
  }

  // 清除会话（用户明确选择新会话）
  const handleClearSession = useCallback(() => {
    localStorage.removeItem('travel_session_id')
    setSessionId(null)
  }, [])

  // 跳转到登录页
  const handleSwitchToLogin = useCallback(() => {
    setCurrentPage('login')
  }, [])

  // 跳过登录
  const handleSwitchToForm = useCallback(() => {
    setCurrentPage('form')
  }, [])

  // 渲染页面
  const renderPage = () => {
    switch (currentPage) {
      case 'login':
        return (
          <LoginPage
            language={language}
            onLanguageChange={setLanguage}
            onLogin={handleLogin}
            onSwitchToForm={handleSwitchToForm}
          />
        )
      case 'form':
        return (
          <TravelForm
            onSubmit={handleFormSubmit}
            userPreferences={userPreferences}
            user={user}
            onLogout={handleLogout}
          />
        )
      case 'itinerary':
        return (
          <ItineraryPage
            formData={formData}
            sessionId={sessionId}
            userId={user?.user_id}
            onSaveSessionId={saveSessionId}
            onClearSession={handleClearSession}
            onNewRequest={handleNewRequest}
          />
        )
      default:
        return <TravelForm onSubmit={handleFormSubmit} />
    }
  }

  return (
    <div className="app">
      {renderPage()}
    </div>
  )
}

export default App