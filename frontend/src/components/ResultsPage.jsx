import React, { useState, useEffect, useRef } from 'react'
import axios from 'axios'
import './ResultsPage.css'

function ResultsPage({ formData, onViewItinerary, onResultsUpdate }) {
  const [loading, setLoading] = useState(true)
  const [currentStep, setCurrentStep] = useState('starting')
  const [results, setResults] = useState({
    tickets: [],
    hotels: [],
    attractions: [],
    restaurants: [],
    itinerary: '',
  })
  const [error, setError] = useState(null)
  
  // 使用 ref 来跟踪请求状态，防止重复请求
  const abortControllerRef = useRef(null)
  const isRequestingRef = useRef(false)

  const parseTicketInfo = (text) => {
    if (!text) return []
    const lines = text.split('\n')
    const tickets = []
    let currentTicket = null

    for (const line of lines.slice(0, 50)) {
      const trainMatch = line.match(/([GDZTKOFS]\d+)/)
      if (trainMatch) {
        if (currentTicket) tickets.push(currentTicket)
        currentTicket = {
          train: trainMatch[1],
          info: line,
        }
      } else if (currentTicket) {
        currentTicket.info += '\n' + line
      }
    }
    if (currentTicket) tickets.push(currentTicket)
    return tickets.slice(0, 5)
  }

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

    const fetchResults = async () => {
      // 创建新的 AbortController
      const abortController = new AbortController()
      abortControllerRef.current = abortController
      isRequestingRef.current = true

      try {
        setLoading(true)
        setError(null)

        // 使用 POST 请求 + ReadableStream 接收流式数据
        const response = await fetch('/api/travel', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify(formData),
          signal: abortController.signal, // 添加 signal 以支持取消
        })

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
                  setResults(prev => ({
                    ...prev,
                    ...data.result,
                  }))
                  setCurrentStep('complete')
                  setLoading(false)
                  onResultsUpdate(data.result)
                } else if (data.node) {
                  // 更新进度
                  const nodeStepMap = {
                    'query_train_tickets': 'tickets_done',
                    'fetch_city_recommendations': 'tables_done',
                    'plan_routes': 'routes_done',
                    'craft_itinerary': 'itinerary_done',
                  }
                  if (nodeStepMap[data.node]) {
                    setCurrentStep(nodeStepMap[data.node])
                  }

                  // 更新结果
                  if (data.node === 'query_train_tickets' && data.data.ticket_notes) {
                    setResults(prev => ({
                      ...prev,
                      tickets: parseTicketInfo(data.data.ticket_notes),
                    }))
                  } else if (data.node === 'fetch_city_recommendations') {
                    setResults(prev => ({
                      ...prev,
                      hotels: (data.data.hotels_table || []).slice(0, 10),
                      attractions: (data.data.attractions_table || []).slice(0, 10),
                      restaurants: (data.data.restaurants_table || []).slice(0, 10),
                    }))
                  } else if (data.node === 'craft_itinerary' && data.data.itinerary) {
                    setResults(prev => {
                      const updated = {
                        ...prev,
                        itinerary: data.data.itinerary,
                      }
                      onResultsUpdate(updated)
                      return updated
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

    fetchResults()

    // 清理函数：组件卸载或 formData 变化时取消请求
    return () => {
      if (abortControllerRef.current) {
        abortControllerRef.current.abort()
        abortControllerRef.current = null
      }
      isRequestingRef.current = false
    }
  }, [formData])

  const stepInfo = {
    starting: '🔄 正在解析您的需求...',
    tickets_done: '✅ 车票信息已获取，正在获取酒店、景点、餐厅信息...',
    tables_done: '✅ 酒店、景点、餐厅信息已获取，正在规划路线...',
    routes_done: '✅ 路线规划已完成，正在生成行程...',
    itinerary_done: '✅ 行程规划已生成！',
    complete: '✅ 所有信息已生成完成！',
  }

  return (
    <div className="results-page">
      <div className="results-container">
        <div className="results-main">
          <h1>推荐结果</h1>

          {loading && (
            <div className="loading-indicator">
              <div className="spinner"></div>
              <p>{stepInfo[currentStep] || stepInfo.starting}</p>
            </div>
          )}

          {error && (
            <div className="error-message">
              <p>❌ 生成推荐时出错：{error}</p>
            </div>
          )}

          {!loading && !error && (
            <>
              <section className="results-section">
                <h2>车票信息（前5条）</h2>
                {results.tickets && results.tickets.length > 0 ? (
                  <div className="tickets-list">
                    {results.tickets.map((ticket, idx) => (
                      <div key={idx} className="ticket-card">
                        <h3>车次 {ticket.train}</h3>
                        <pre>{ticket.info}</pre>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="no-data">暂无车票信息</p>
                )}
              </section>

              <section className="results-section">
                <h2>酒店推荐（前10条）</h2>
                {results.hotels && results.hotels.length > 0 ? (
                  <div className="table-container">
                    <table>
                      <thead>
                        <tr>
                          <th>名称</th>
                          <th>地点</th>
                          <th>平均房价</th>
                          <th>星级</th>
                        </tr>
                      </thead>
                      <tbody>
                        {results.hotels.map((hotel, idx) => (
                          <tr key={idx}>
                            <td>{hotel.name || '未知'}</td>
                            <td>{hotel.location || '未知'}</td>
                            <td>{hotel.avg_price || '未知'}</td>
                            <td>{hotel.star_rating || '未知'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="no-data">暂无酒店推荐</p>
                )}
              </section>

              <section className="results-section">
                <h2>景点推荐（前10条）</h2>
                {results.attractions && results.attractions.length > 0 ? (
                  <div className="table-container">
                    <table>
                      <thead>
                        <tr>
                          <th>名称</th>
                          <th>地址</th>
                          <th>开放时间</th>
                          <th>门票价格</th>
                          <th>特色标签</th>
                        </tr>
                      </thead>
                      <tbody>
                        {results.attractions.map((attr, idx) => (
                          <tr key={idx}>
                            <td>{attr.name || '未知'}</td>
                            <td>{attr.address || '未知'}</td>
                            <td>{attr.opening_hours || '未知'}</td>
                            <td>{attr.ticket_price || '未知'}</td>
                            <td>{(attr.tags || []).join(', ') || '未知'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="no-data">暂无景点推荐</p>
                )}
              </section>

              <section className="results-section">
                <h2>餐厅推荐（前10条）</h2>
                {results.restaurants && results.restaurants.length > 0 ? (
                  <div className="table-container">
                    <table>
                      <thead>
                        <tr>
                          <th>名称</th>
                          <th>地址</th>
                          <th>人均消费</th>
                          <th>菜系</th>
                        </tr>
                      </thead>
                      <tbody>
                        {results.restaurants.map((rest, idx) => (
                          <tr key={idx}>
                            <td>{rest.name || '未知'}</td>
                            <td>{rest.address || '未知'}</td>
                            <td>{rest.avg_cost || '未知'}</td>
                            <td>{rest.cuisine || '未知'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="no-data">暂无餐厅推荐</p>
                )}
              </section>

              <button onClick={onViewItinerary} className="view-itinerary-btn">
                生成行程规划
              </button>
            </>
          )}
        </div>

        <div className="results-sidebar">
          <h3>您的需求</h3>
          <div className="sidebar-content">
            <p><strong>出发城市：</strong>{formData?.origin_city}</p>
            <p><strong>到达城市：</strong>{formData?.destination_city}</p>
            <p><strong>出发时间：</strong>{formData?.start_date}</p>
            <p><strong>返程时间：</strong>{formData?.end_date}</p>
            <p><strong>停留天数：</strong>{formData?.days}天</p>
            <p><strong>人数：</strong>{formData?.people}人</p>
            <p><strong>预算：</strong>{formData?.budget}</p>
            {formData?.food_preferences && (
              <p><strong>食物偏好：</strong>{formData.food_preferences}</p>
            )}
            {formData?.hotel_preferences && (
              <p><strong>酒店偏好：</strong>{formData.hotel_preferences}</p>
            )}
            {formData?.must_visit && (
              <p><strong>必去景点：</strong>{formData.must_visit}</p>
            )}
            {formData?.interests && (
              <p><strong>感兴趣领域：</strong>{formData.interests}</p>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

export default ResultsPage

