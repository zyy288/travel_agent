import React, { useState, useEffect, useCallback } from 'react'
import TravelForm from './components/TravelForm'
import ItineraryPage from './components/ItineraryPage'
import './App.css'

function App() {
  const [currentPage, setCurrentPage] = useState('form')
  const [formData, setFormData] = useState(null)
  const [sessionId, setSessionId] = useState(null)

  // 组件加载时从 localStorage 恢复 session_id
  useEffect(() => {
    const savedSessionId = localStorage.getItem('travel_session_id')
    if (savedSessionId) {
      setSessionId(savedSessionId)
    }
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
    // 注意：不清除 session_id，因为用户可能还要继续使用同一会话
  }

  // 清除会话（用户明确选择新会话）
  const handleClearSession = useCallback(() => {
    localStorage.removeItem('travel_session_id')
    setSessionId(null)
  }, [])

  return (
    <div className="app">
      {currentPage === 'form' && (
        <TravelForm onSubmit={handleFormSubmit} />
      )}
      {currentPage === 'itinerary' && (
        <ItineraryPage
          formData={formData}
          sessionId={sessionId}
          onSaveSessionId={saveSessionId}
          onClearSession={handleClearSession}
          onNewRequest={handleNewRequest}
        />
      )}
    </div>
  )
}

export default App

