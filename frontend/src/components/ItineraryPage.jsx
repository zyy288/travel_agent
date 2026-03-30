import React, { useState, useEffect, useRef } from 'react'
import ReactMarkdown from 'react-markdown'
import './ItineraryPage.css'

// 图片组件（需要在组件外部定义，避免每次渲染都重新创建）
const ImageComponent = ({ node, ...props }) => {
  const [imageError, setImageError] = useState(false)
  const [imageLoading, setImageLoading] = useState(true)
  
  // 如果图片URL是外部URL，使用代理端点
  const getImageUrl = (src) => {
    if (!src) return null
    // 如果是外部URL（http://或https://开头），使用代理
    if (src.startsWith('http://') || src.startsWith('https://')) {
      return `/api/image-proxy?url=${encodeURIComponent(src)}`
    }
    // 如果是相对路径，直接使用
    return src
  }
  
  const imageUrl = getImageUrl(props.src)
  
  // 如果图片加载失败，静默处理，不显示任何错误信息
  if (imageError || !imageUrl) {
    return null
  }
  
  return (
    <div style={{ position: 'relative', margin: '1rem 0' }}>
      {imageLoading && (
        <div style={{
          position: 'absolute',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          background: '#f0f0f0',
          borderRadius: '8px',
          zIndex: 1,
        }}>
          <div className="spinner-small"></div>
        </div>
      )}
      <img
        {...props}
        src={imageUrl}
        style={{
          maxWidth: '100%',
          height: 'auto',
          borderRadius: '8px',
          margin: '1rem 0',
          boxShadow: '0 4px 12px rgba(0,0,0,0.15)',
          display: imageError ? 'none' : 'block',
          opacity: imageLoading ? 0 : 1,
          transition: 'opacity 0.3s ease',
        }}
        loading="lazy"
        alt={props.alt || '景点图片'}
        onLoad={() => {
          setImageLoading(false)
          setImageError(false)
        }}
        onError={(e) => {
          // 静默处理错误，不显示任何错误信息
          setImageLoading(false)
          setImageError(true)
          // 只在控制台记录错误（用于调试）
          console.debug('图片加载失败（已静默处理）:', {
            alt: props.alt,
            src: imageUrl,
            timestamp: new Date().toISOString(),
          })
        }}
      />
    </div>
  )
}

// 为行程单添加图标
function addIconsToItinerary(itinerary) {
  if (!itinerary) return itinerary
  
  let result = itinerary
  
  // 替换"行前要点"部分的关键词为图标
  result = result.replace(/- 出发城市[：:]\s*([^\n]+)/g, '- 🚄 出发城市：$1')
  result = result.replace(/- 出行日期[：:]\s*([^\n]+)/g, '- 📅 出行日期：$1')
  result = result.replace(/- 停留天数[：:]\s*([^\n]+)/g, '- ⏰ 停留天数：$1')
  result = result.replace(/- 人数[：:]\s*([^\n]+)/g, '- 👥 人数：$1')
  result = result.replace(/- 预算[：:]\s*([^\n]+)/g, '- 💰 预算：$1')
  
  // 为其他部分也添加图标
  result = result.replace(/## 交通与票务/g, '## 🚂 交通与票务')
  result = result.replace(/## 城市体验推荐/g, '## 🏙️ 城市体验推荐')
  result = result.replace(/## 路线与动线/g, '## 🗺️ 路线与动线')
  result = result.replace(/## 提示/g, '## ⚠️ 提示')
  
  return result
}

// 翻译文本
const translations = {
  zh: {
    loadingTitle: '正在为您生成行程单',
    errorTitle: '生成行程单时出错',
    retryButton: '重新开始',
    itineraryTitle: '您的专属行程单',
    viewEvaluation: '📊 查看行程单评分',
    loadingImages: '🔄 正在加载图片...',
    browseImages: '🖼️ 浏览图片',
    exporting: '⏳ 正在导出...',
    export: '⬇️ 导出',
    exportHtml: '🌐 导出为 HTML',
    exportMd: '📝 导出为 Markdown',
    exportingHtml: '⏳ 正在导出 HTML...',
    exportingMd: '⏳ 正在导出 MD...',
    newRequest: '规划新行程',
    modificationTitle: '💬 修改建议',
    placeholderModify: '例如：我想增加一些文化景点，或者删除某个景点...',
    processing: '处理中...',
    submitModify: '提交修改',
    evaluationTitle: '行程单质量评分',
    totalScore: '总分',
    score: '分',
    reasonLabel: '得分为0的理由：',
    evidenceLabel: '原文引用：',
    executionTime: '执行时长:',
    seconds: '秒',
    steps: {
      starting: '正在解析您的需求...',
      tickets_done: '车票信息已获取，正在获取酒店、景点、餐厅信息...',
      tables_done: '酒店、景点、餐厅信息已获取，正在规划路线...',
      routes_done: '路线规划已完成，正在生成行程...',
      itinerary_done: '行程规划已生成，正在对行程单进行评分...',
      evaluating: '正在对行程单进行评分...',
      complete: '所有信息已生成完成！',
    },
    modifySteps: {
      starting: '正在解析您的修改需求...',
      tickets_done: '车票信息已获取，正在获取酒店、景点、餐厅信息...',
      tables_done: '酒店、景点、餐厅信息已获取，正在规划路线...',
      routes_done: '路线规划已完成，正在修改行程...',
      itinerary_done: '行程修改已完成，正在对行程单进行评分...',
      evaluating: '正在对行程单进行评分...',
      complete: '所有修改已完成！',
    },
  },
  en: {
    loadingTitle: 'Generating Your Itinerary',
    errorTitle: 'Error Generating Itinerary',
    retryButton: 'Start Over',
    itineraryTitle: 'Your Personalized Itinerary',
    viewEvaluation: '📊 View Itinerary Score',
    loadingImages: '🔄 Loading Images...',
    browseImages: '🖼️ Browse Images',
    exporting: '⏳ Exporting...',
    export: '⬇️ Export',
    exportHtml: '🌐 Export as HTML',
    exportMd: '📝 Export as Markdown',
    exportingHtml: '⏳ Exporting HTML...',
    exportingMd: '⏳ Exporting MD...',
    newRequest: 'Plan New Trip',
    modificationTitle: '💬 Modification Suggestions',
    placeholderModify: 'e.g., I want to add some cultural attractions, or remove a certain attraction...',
    processing: 'Processing...',
    submitModify: 'Submit Modification',
    evaluationTitle: 'Itinerary Quality Score',
    totalScore: 'Total Score',
    score: 'points',
    reasonLabel: 'Reason for 0 points:',
    evidenceLabel: 'Original Text Citation:',
    executionTime: 'Execution Time:',
    seconds: 'seconds',
    steps: {
      starting: 'Parsing your requirements...',
      tickets_done: 'Train ticket information retrieved, fetching hotel, attraction, and restaurant information...',
      tables_done: 'Hotel, attraction, and restaurant information retrieved, planning routes...',
      routes_done: 'Route planning completed, generating itinerary...',
      itinerary_done: 'Itinerary generated, evaluating itinerary quality...',
      evaluating: 'Evaluating itinerary quality...',
      complete: 'All information has been generated!',
    },
    modifySteps: {
      starting: 'Parsing your modification request...',
      tickets_done: 'Train ticket information retrieved, fetching hotel, attraction, and restaurant information...',
      tables_done: 'Hotel, attraction, and restaurant information retrieved, planning routes...',
      routes_done: 'Route planning completed, modifying itinerary...',
      itinerary_done: 'Itinerary modification completed, evaluating itinerary quality...',
      evaluating: 'Evaluating itinerary quality...',
      complete: 'All modifications completed!',
    },
  },
}

function ItineraryPage({ formData, sessionId, userId, onSaveSessionId, onClearSession, onBack, onNewRequest }) {
  const [loading, setLoading] = useState(true)
  const [currentStep, setCurrentStep] = useState('starting')
  const [itinerary, setItinerary] = useState('')
  const [error, setError] = useState(null)
  const [modification, setModification] = useState('')
  const [modifying, setModifying] = useState(false)
  const [modifyStep, setModifyStep] = useState('starting')
  const [previousState, setPreviousState] = useState(null)
  const [images, setImages] = useState([])
  const [loadingImages, setLoadingImages] = useState(false)
  const [imagesError, setImagesError] = useState(null)
  const [itineraryWithImages, setItineraryWithImages] = useState(null)
  const [exportingMd, setExportingMd] = useState(false)
  const [exportingHtml, setExportingHtml] = useState(false)
  const [exportError, setExportError] = useState(null)
  const [showExportMenu, setShowExportMenu] = useState(false)
  const [evaluation, setEvaluation] = useState(null)
  const [showEvaluation, setShowEvaluation] = useState(false)
  
  // 获取当前语言的翻译文本
  const language = formData?.preferred_language || 'zh'
  const t = translations[language] || translations.zh
  
  // 使用 ref 来跟踪请求状态，防止重复请求
  const abortControllerRef = useRef(null)
  const isRequestingRef = useRef(false)

  useEffect(() => {
    if (!formData) return

    // 如果已有请求在进行，取消它
    if (abortControllerRef.current) {
      abortControllerRef.current.abort()
      abortControllerRef.current = null
    }
    
    // 如果已有请求在进行，直接返回（防止重复请求）
    if (isRequestingRef.current) {
      console.log('已有请求在进行，跳过重复请求')
      return
    }

    const fetchItinerary = async () => {
      // 创建新的 AbortController
      const abortController = new AbortController()
      abortControllerRef.current = abortController
      isRequestingRef.current = true

      try {
        setLoading(true)
        setError(null)

        // 构建请求数据，包含 session_id 和 user_id
        const requestData = {
          ...formData,
          session_id: sessionId,
          user_id: userId || undefined,
        }

        const response = await fetch('/api/travel', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify(requestData),
          signal: abortController.signal, // 添加 signal 以支持取消
        })

        // 从响应头获取 session_id（如果是新会话）
        const newSessionId = response.headers.get('X-Session-ID')
        if (newSessionId && newSessionId !== sessionId && onSaveSessionId) {
          onSaveSessionId(newSessionId)
        }

        if (!response.ok) {
          throw new Error('请求失败')
        }

        const reader = response.body.getReader()
        const decoder = new TextDecoder()
        let buffer = ''

        while (true) {
          // 检查是否已取消
          if (abortController.signal.aborted) {
            console.log('请求已被取消')
            return
          }

          const { done, value } = await reader.read()
          if (done) break

          buffer += decoder.decode(value, { stream: true })
          const lines = buffer.split('\n\n')
          buffer = lines.pop() || ''

          for (const line of lines) {
            // 再次检查是否已取消
            if (abortController.signal.aborted) {
              return
            }

            if (line.startsWith('data: ')) {
              try {
                const data = JSON.parse(line.slice(6))
                
                if (data.type === 'error') {
                  setError(data.message)
                  setLoading(false)
                  return
                }
                
                if (data.type === 'complete') {
                  if (data.result.itinerary) {
                    setItinerary(data.result.itinerary)
                  }
                  if (data.result.evaluation) {
                    setEvaluation(data.result.evaluation)
                  }
                  setCurrentStep('complete')
                  setLoading(false)
                } else if (data.node) {
                  // 更新进度
                  const nodeStepMap = {
                    'query_train_tickets': 'tickets_done',
                    'fetch_city_recommendations': 'tables_done',
                    'plan_routes': 'routes_done',
                    'craft_itinerary': 'itinerary_done',
                    'evaluate_itinerary': 'evaluating',
                  }
                  if (nodeStepMap[data.node]) {
                    setCurrentStep(nodeStepMap[data.node])
                  }

                  // 如果行程已生成，立即显示（临时显示，evaluate_itinerary 会更新为最终版本）
                  if (data.node === 'craft_itinerary' && data.data.itinerary) {
                    setItinerary(data.data.itinerary)
                  }
                  
                  // 如果评分完成，保存评分结果，并更新为最终选择的行程单
                  if (data.node === 'evaluate_itinerary' && data.data.evaluation) {
                    setEvaluation(data.data.evaluation)
                    // 重要：evaluate_itinerary 节点返回的 itinerary 是最终选择的最佳行程单，必须使用它
                    if (data.data.itinerary) {
                      setItinerary(data.data.itinerary)
                    }
                    setLoading(false)
                    setCurrentStep('complete')
                  }
                  
                  // 保存状态用于后续修改
                  if (data.type === 'complete' && data.result) {
                    setPreviousState({
                      trip_preferences: data.result.trip_preferences,
                      ticket_notes: data.result.ticket_notes,
                      city_recommendations: data.result.city_recommendations,
                      route_notes: data.result.route_notes,
                      itinerary: data.result.itinerary,
                      hotels_table: data.result.hotels_table,
                      attractions_table: data.result.attractions_table,
                      restaurants_table: data.result.restaurants_table,
                      conversation_round: data.result.conversation_round,
                      conversation_history: data.result.conversation_history,
                      evaluation: data.result.evaluation,
                    })
                  }
                }
              } catch (e) {
                console.error('解析数据失败:', e)
              }
            }
          }
        }
      } catch (err) {
        // 如果是取消错误，不显示错误信息
        if (err.name === 'AbortError') {
          console.log('请求已被取消')
          return
        }
        setError(err.message)
        setLoading(false)
      } finally {
        // 清理状态
        abortControllerRef.current = null
        isRequestingRef.current = false
      }
    }

    fetchItinerary()

    // 清理函数：组件卸载或 formData 变化时取消请求
    return () => {
      if (abortControllerRef.current) {
        abortControllerRef.current.abort()
        abortControllerRef.current = null
      }
      isRequestingRef.current = false
    }
  }, [formData])

  const handleModify = async () => {
    if (!modification.trim()) return

    setModifying(true)
    setModifyStep('starting')
    try {
      const response = await fetch('/api/followup', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          user_request: modification,
          deep_thinking: formData?.deep_thinking || false,
          session_id: sessionId,  // 传递 session_id
          user_id: userId || undefined,  // 传递 user_id
          preferred_language: formData?.preferred_language || 'zh',  // 传递语言偏好
        }),
      })

      // 从响应头获取 session_id（如果需要）
      const newSessionId = response.headers.get('X-Session-ID')
      if (newSessionId && newSessionId !== sessionId && onSaveSessionId) {
        onSaveSessionId(newSessionId)
      }

      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n\n')
        buffer = lines.pop() || ''

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            try {
              const data = JSON.parse(line.slice(6))
              
              if (data.type === 'error') {
                setError(data.message)
                setModifying(false)
                return
              }
              
              // 更新进度
              if (data.node) {
                const nodeStepMap = {
                  'query_train_tickets': 'tickets_done',
                  'fetch_city_recommendations': 'tables_done',
                  'plan_routes': 'routes_done',
                  'craft_itinerary': 'itinerary_done',
                  'evaluate_itinerary': 'evaluating',
                }
                if (nodeStepMap[data.node]) {
                  setModifyStep(nodeStepMap[data.node])
                }
                
                // 如果行程已生成，立即显示
                if (data.node === 'craft_itinerary' && data.data.itinerary) {
                  setItinerary(data.data.itinerary)
                }
                
                // 如果评分完成，保存评分结果
                if (data.node === 'evaluate_itinerary' && data.data.evaluation) {
                  setEvaluation(data.data.evaluation)
                  setModifying(false)
                  setModifyStep('complete')
                  setModification('')
                }
              }
              
              if (data.type === 'complete' && data.result) {
                if (data.result.itinerary) {
                  setItinerary(data.result.itinerary)
                  setModification('')
                }
                if (data.result.evaluation) {
                  setEvaluation(data.result.evaluation)
                }
                
                // 更新状态
                setPreviousState({
                  trip_preferences: data.result.trip_preferences,
                  ticket_notes: data.result.ticket_notes,
                  city_recommendations: data.result.city_recommendations,
                  route_notes: data.result.route_notes,
                  itinerary: data.result.itinerary,
                  hotels_table: data.result.hotels_table,
                  attractions_table: data.result.attractions_table,
                  restaurants_table: data.result.restaurants_table,
                  conversation_round: data.result.conversation_round,
                  conversation_history: data.result.conversation_history,
                  evaluation: data.result.evaluation,
                })
                setModifying(false)
                setModifyStep('complete')
              }
            } catch (e) {
              console.error('解析失败:', e)
            }
          }
        }
      }
    } catch (error) {
      console.error('修改失败:', error)
      setError(error.message)
      setModifying(false)
    }
  }
  
  const handleLoadImages = async () => {
    if (!itinerary || !formData?.destination_city) {
      setImagesError('缺少行程单或目的地信息')
      return
    }
    
    setLoadingImages(true)
    setImagesError(null)
    
    try {
      const response = await fetch('/api/images', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          itinerary: itinerary,
          destination: formData.destination_city,
        }),
      })
      
      if (!response.ok) {
        throw new Error('获取图片失败')
      }
      
      const result = await response.json()
      
      if (result.success) {
        setImages(result.images)
        // 如果返回了插入图片后的行程单，更新行程单内容
        if (result.itinerary_with_images) {
          setItineraryWithImages(result.itinerary_with_images)
        }
        if (result.images.length === 0) {
          setImagesError('未能找到相关图片，请稍后重试')
        }
      } else {
        setImagesError(result.message || '获取图片失败')
      }
    } catch (error) {
      console.error('加载图片失败:', error)
      setImagesError(`加载图片失败：${error.message}`)
    } finally {
      setLoadingImages(false)
    }
  }

  const handleExportMd = async () => {
    const contentToExport = itineraryWithImages || itinerary
    if (!contentToExport) {
      setExportError('当前没有可导出的行程单')
      return
    }

    setExportingMd(true)
    setExportError(null)

    try {
      const response = await fetch('/api/export-itinerary', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          itinerary: contentToExport,
          origin_city: formData?.origin_city,
          destination: formData?.destination_city,
          start_date: formData?.start_date,
          end_date: formData?.end_date,
          days: formData?.days,
          budget: formData?.budget,
        }),
      })

      if (!response.ok) {
        throw new Error('导出失败，请稍后重试')
      }

      const blob = await response.blob()
      const disposition = response.headers.get('content-disposition') || ''
      let filename = 'itinerary.md'
      const match = disposition.match(/filename\*?=(?:UTF-8''|")(.*?)(?:;|$)/i)
      if (match && match[1]) {
        try {
          filename = decodeURIComponent(match[1].replace(/"/g, ''))
        } catch (err) {
          filename = match[1].replace(/"/g, '') || filename
        }
      }

      const url = window.URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = filename
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
      window.URL.revokeObjectURL(url)
    } catch (error) {
      setExportError(error.message || '导出 Markdown 失败，请稍后重试')
    } finally {
      setExportingMd(false)
    }
  }

  const handleExportHtml = async () => {
    const contentToExport = itineraryWithImages || itinerary
    if (!contentToExport) {
      setExportError('当前没有可导出的行程单')
      return
    }

    setExportingHtml(true)
    setExportError(null)

    try {
      const response = await fetch('/api/export-itinerary-html', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          itinerary: contentToExport,
          origin_city: formData?.origin_city,
          destination: formData?.destination_city,
          start_date: formData?.start_date,
          end_date: formData?.end_date,
          days: formData?.days,
          budget: formData?.budget,
        }),
      })

      if (!response.ok) {
        const data = await response.json().catch(() => ({}))
        const msg = data?.detail || '导出 HTML 失败，请稍后重试'
        throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg))
      }

      const blob = await response.blob()
      const disposition = response.headers.get('content-disposition') || ''
      let filename = 'itinerary.html'
      const match = disposition.match(/filename\*?=(?:UTF-8''|")(.*?)(?:;|$)/i)
      if (match && match[1]) {
        try {
          filename = decodeURIComponent(match[1].replace(/"/g, ''))
        } catch (err) {
          filename = match[1].replace(/"/g, '') || filename
        }
      }

      const url = window.URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = filename
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
      window.URL.revokeObjectURL(url)
    } catch (error) {
      setExportError(error.message || '导出 HTML 失败，请稍后重试')
    } finally {
      setExportingHtml(false)
    }
  }

  const toggleExportMenu = () => {
    setShowExportMenu(prev => !prev)
  }

  const handleExportOption = (type) => {
    setShowExportMenu(false)
    if (type === 'html') handleExportHtml()
    else handleExportMd()
  }
  
  // 使用翻译的步骤信息
  const modifyStepInfo = t.modifySteps
  const stepInfo = t.steps

  return (
    <div className="itinerary-page">
      <div className="itinerary-container">
        {loading && (
          <div className="loading-screen">
            <div className="loading-content">
              <div className="spinner-large"></div>
              <h2>{t.loadingTitle}</h2>
              <p className="loading-step">{stepInfo[currentStep] || stepInfo.starting}</p>
              <div className="loading-progress">
                <div className="progress-bar">
                  <div 
                    className="progress-fill"
                    style={{
                      width: currentStep === 'starting' ? '15%' :
                             currentStep === 'tickets_done' ? '30%' :
                             currentStep === 'tables_done' ? '45%' :
                             currentStep === 'routes_done' ? '60%' :
                             currentStep === 'itinerary_done' ? '80%' :
                             currentStep === 'evaluating' ? '95%' :
                             currentStep === 'complete' ? '100%' : '0%'
                    }}
                  ></div>
                </div>
              </div>
            </div>
          </div>
        )}

        {error && (
          <div className="error-screen">
            <div className="error-content">
              <div className="error-icon">❌</div>
              <h2>{t.errorTitle}</h2>
              <p>{error}</p>
              <button onClick={() => onNewRequest && onNewRequest()} className="retry-button">
                {t.retryButton}
              </button>
            </div>
          </div>
        )}

        {!loading && !error && itinerary && (
          <div className="itinerary-main">
            <div className="itinerary-header">
              <h1>{t.itineraryTitle}</h1>
              <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap' }}>
                {evaluation && (
                  <button 
                    onClick={() => setShowEvaluation(true)} 
                    className="view-evaluation-btn"
                  >
                    {t.viewEvaluation}
                  </button>
                )}
                <button 
                  onClick={handleLoadImages} 
                  className="browse-images-btn"
                  disabled={loadingImages}
                >
                  {loadingImages ? t.loadingImages : t.browseImages}
                </button>
                <div style={{ position: 'relative' }}>
                  <button
                  onClick={toggleExportMenu}
                  className="browse-images-btn"
                  disabled={exportingMd || exportingHtml}
                >
                  {exportingMd || exportingHtml ? t.exporting : t.export}
                  </button>
                  {showExportMenu && (
                    <div
                      style={{
                        position: 'absolute',
                        top: '110%',
                        left: 0,
                        background: '#fff',
                        border: '1px solid #ddd',
                        borderRadius: '8px',
                        boxShadow: '0 4px 12px rgba(0,0,0,0.1)',
                        zIndex: 10,
                        minWidth: '140px',
                        overflow: 'hidden'
                      }}
                    >
                      <button
                        style={{ width: '100%', padding: '0.5rem 0.75rem', border: 'none', background: 'white', textAlign: 'left' }}
                        onClick={() => handleExportOption('html')}
                        disabled={exportingHtml}
                      >
                        {exportingHtml ? t.exportingHtml : t.exportHtml}
                      </button>
                      <button
                        style={{ width: '100%', padding: '0.5rem 0.75rem', border: 'none', background: 'white', textAlign: 'left' }}
                        onClick={() => handleExportOption('md')}
                        disabled={exportingMd}
                      >
                        {exportingMd ? t.exportingMd : t.exportMd}
                      </button>
                    </div>
                  )}
                </div>
                <button onClick={() => onNewRequest && onNewRequest()} className="new-request-btn">
                  {t.newRequest}
                </button>
              </div>
            </div>
            
            {imagesError && (
              <div className="images-error">
                <p>❌ {imagesError}</p>
              </div>
            )}
            {exportError && (
              <div className="images-error">
                <p>❌ {exportError}</p>
              </div>
            )}
            
            <div className="itinerary-content">
              <ReactMarkdown
                components={{
                  img: ImageComponent,
                }}
              >
                {addIconsToItinerary(itineraryWithImages || itinerary)}
              </ReactMarkdown>
            </div>

            <div className="modification-panel">
              <h3>{t.modificationTitle}</h3>
              {modifying && (
                <div className="modify-loading">
                  <div className="spinner-small"></div>
                  <p>{modifyStepInfo[modifyStep] || modifyStepInfo.starting}</p>
                  <div className="progress-bar-small">
                    <div 
                      className="progress-fill"
                      style={{
                        width: modifyStep === 'starting' ? '20%' :
                               modifyStep === 'tickets_done' ? '40%' :
                               modifyStep === 'tables_done' ? '60%' :
                               modifyStep === 'routes_done' ? '80%' :
                               modifyStep === 'itinerary_done' ? '100%' : '0%'
                      }}
                    ></div>
                  </div>
                </div>
              )}
              <textarea
                value={modification}
                onChange={(e) => setModification(e.target.value)}
                placeholder={t.placeholderModify}
                rows="4"
                disabled={modifying}
              />
              <div className="modification-actions">
                <button
                  onClick={handleModify}
                  disabled={modifying || !modification.trim()}
                  className="submit-mod-btn"
                >
                  {modifying ? t.processing : t.submitModify}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
      
      {/* 评分详情模态框 */}
      {showEvaluation && evaluation && (
        <div className="evaluation-modal-overlay" onClick={() => setShowEvaluation(false)}>
          <div className="evaluation-modal" onClick={(e) => e.stopPropagation()}>
            <div className="evaluation-header">
              <h2>{t.evaluationTitle}</h2>
              <button className="close-btn" onClick={() => setShowEvaluation(false)}>×</button>
            </div>
            <div className="evaluation-content">
              <div className="evaluation-summary">
                <div className="total-score">
                  <span className="score-label">{t.totalScore}</span>
                  <span className="score-value">{evaluation.总分 || evaluation.totalScore || 0}</span>
                  <span className="score-max">/ {evaluation.满分 || evaluation.maxScore || 100}</span>
                </div>
              </div>
              
              {(evaluation.评分详情 || evaluation.evaluationDetails) && (
                <div className="evaluation-details">
                  {Object.entries(evaluation.评分详情 || evaluation.evaluationDetails || {}).map(([key, detail]) => (
                    <div key={key} className="evaluation-item">
                      <div className="evaluation-item-header">
                        <h3>{key}</h3>
                        <div className="evaluation-item-score">
                          <span className="item-score">{detail.得分 || detail.score || 0}</span>
                          <span className="item-max">/ {detail.满分 || detail.maxScore || 10}</span>
                        </div>
                      </div>
                      {(detail.子要点 || detail.subCriteria) && (
                        <div className="evaluation-sub-items">
                          {Object.entries(detail.子要点 || detail.subCriteria || {}).map(([subKey, subScore]) => {
                            const reasons = detail.子要点理由 || detail.subCriteriaReasons || {};
                            const reasonInfo = reasons[subKey];
                            const hasReason = reasonInfo && reasonInfo.reason && subScore === 0;
                            
                            return (
                              <div key={subKey} className="evaluation-sub-item">
                                <div className="sub-item-header">
                                  <span className="sub-item-name">{subKey}</span>
                                  <span className={`sub-item-score ${subScore > 0 ? 'has-score' : 'no-score'}`}>
                                    {subScore > 0 ? '✓' : '✗'} {subScore}{t.score}
                                  </span>
                                </div>
                                {hasReason && (
                                  <div className="sub-item-reason">
                                    <div className="reason-label">{t.reasonLabel}</div>
                                    <div className="reason-text">{reasonInfo.reason}</div>
                                    {reasonInfo.evidence && reasonInfo.evidence.length > 0 && (
                                      <div className="evidence-section">
                                        <div className="evidence-label">{t.evidenceLabel}</div>
                                        {reasonInfo.evidence.map((evidence, idx) => (
                                          <div key={idx} className="evidence-item">
                                            <span className="evidence-quote">"</span>
                                            {evidence}
                                            <span className="evidence-quote">"</span>
                                          </div>
                                        ))}
                                      </div>
                                    )}
                                  </div>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      )}
                      {detail['执行时长（秒）'] && (
                        <div className="evaluation-meta">
                          {t.executionTime} {detail['执行时长（秒）']}{t.seconds}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default ItineraryPage
