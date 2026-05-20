/* ============================================
   体操舞蹈教学视频库网站 - 交互功能脚本
   ============================================ */

// ============================================
// 视频数据
// ============================================

// videoData 定义见 video-data.js (VIDEO_DATA)
const videoData = typeof VIDEO_DATA !== 'undefined' ? VIDEO_DATA : [];

// ============================================
// 全局变量
// ============================================

let currentPage = 1;
const itemsPerPage = 6;
let filteredVideos = [...videoData];
/** 当前选中的分类（空字符串表示「全部」） */
let selectedCategory = '';
const LIBRARY_CATEGORIES = ['基础动作', '舞蹈组合', '技巧训练', '表演展示'];

function normalizeLibraryCategory(raw) {
    if (raw == null || raw === '') return '';
    var s = String(raw).trim();
    try {
        s = decodeURIComponent(s.replace(/\+/g, ' '));
    } catch (e) {
        /* 保持原值 */
    }
    if (LIBRARY_CATEGORIES.indexOf(s) >= 0) return s;
    for (var i = 0; i < LIBRARY_CATEGORIES.length; i++) {
        if (s.indexOf(LIBRARY_CATEGORIES[i]) >= 0) return LIBRARY_CATEGORIES[i];
    }
    return '';
}
let selectedDifficulties = [];
let searchQuery = '';
let currentSort = 'newest';

function getPagePath() {
    return window.location.pathname.toLowerCase();
}

function isVideoLibraryPage() {
    return getPagePath().includes('video-library');
}

function isVideoDetailPage() {
    return getPagePath().includes('video-detail');
}

function isUserCenterPage() {
    return getPagePath().includes('user-center');
}

// ============================================
// 导航栏功能
// ============================================

function initNavbar() {
    const navbar = document.querySelector('.navbar');
    
    if (navbar) {
        // 滚动时改变导航栏样式
        window.addEventListener('scroll', function() {
            if (window.scrollY > 50) {
                navbar.classList.add('scrolled');
            } else {
                navbar.classList.remove('scrolled');
            }
        });
    }
}

// ============================================
// 移动端菜单功能
// ============================================

function initMobileMenu() {
    const navbarToggle = document.querySelector('.navbar-toggle');
    const navbarMenu = document.querySelector('.navbar-menu');
    
    if (navbarToggle && navbarMenu) {
        navbarToggle.addEventListener('click', function() {
            navbarMenu.classList.toggle('active');
        });
        
        // 点击菜单项后关闭菜单
        const navbarLinks = navbarMenu.querySelectorAll('.navbar-link');
        navbarLinks.forEach(link => {
            link.addEventListener('click', function() {
                navbarMenu.classList.remove('active');
            });
        });
        
        // 点击页面其他区域关闭菜单
        document.addEventListener('click', function(event) {
            if (!navbarToggle.contains(event.target) && !navbarMenu.contains(event.target)) {
                navbarMenu.classList.remove('active');
            }
        });
    }
}

// ============================================
// 首页功能
// ============================================

function initHomePage() {
    renderRecommendedVideos();
}

function renderRecommendedVideos() {
    const container = document.querySelector('.recommended-videos-grid');
    if (!container) return;
    
    // 获取前6个视频作为推荐
    const recommendedVideos = videoData.slice(0, 6);
    
    container.innerHTML = recommendedVideos.map(video => createVideoCard(video)).join('');
    
    // 添加点击事件
    const videoCards = container.querySelectorAll('.video-card');
    videoCards.forEach((card, index) => {
        card.addEventListener('click', function() {
            navigateToVideoDetail(recommendedVideos[index].id);
        });
    });
}

// ============================================
// 视频库页面功能
// ============================================

function initVideoLibrary() {
    if (!videoData.length) {
        var grid = document.getElementById('videosGrid');
        if (grid) {
            grid.innerHTML = '<div class="no-results library-no-results"><p class="library-no-results__title">视频数据加载失败</p><p class="library-no-results__hint">请刷新页面或检查网络后重试</p></div>';
        }
        return;
    }

    loadFiltersFromURL();

    initSearch();
    initLibraryCategoryChips();
    filterVideos();
    initPagination();
    syncLibraryCategoryUI();
}

function setSelectedCategory(category) {
    selectedCategory = category || '';
    currentPage = 1;
    syncLibraryCategoryUI();
    filterVideos();
    updateURL();
}

function initLibraryCategoryChips() {
    document.querySelectorAll('.library-chip').forEach(function(chip) {
        chip.addEventListener('click', function() {
            const category = chip.getAttribute('data-category');
            setSelectedCategory(category === null ? '' : category);
        });
    });
}

function syncLibraryCategoryUI() {
    document.querySelectorAll('.library-chip').forEach(function(chip) {
        const category = chip.getAttribute('data-category') || '';
        const isAll = chip.classList.contains('library-chip--all');
        const active = isAll
            ? !selectedCategory
            : selectedCategory === category;
        chip.classList.toggle('active', active);
        chip.setAttribute('aria-selected', active ? 'true' : 'false');
    });

}

function initSearch() {
    const searchInput = document.getElementById('searchInput');
    const clearButton = document.getElementById('clearSearch');
    
    if (searchInput) {
        // 设置初始值
        if (searchQuery) {
            searchInput.value = searchQuery;
            if (clearButton) clearButton.classList.remove('is-hidden');
        }
        
        // 实时搜索
        searchInput.addEventListener('input', function(e) {
            searchQuery = e.target.value.toLowerCase().trim();
            
            if (clearButton) {
                clearButton.classList.toggle('is-hidden', !searchQuery);
            }
            
            currentPage = 1;
            filterVideos();
            updateURL();
        });
    }
    
    // 清除搜索
    if (clearButton) {
        clearButton.addEventListener('click', function() {
            searchQuery = '';
            searchInput.value = '';
            if (clearButton) clearButton.classList.add('is-hidden');
            currentPage = 1;
            filterVideos();
            updateURL();
        });
    }
}

function filterVideos() {
    filteredVideos = videoData.filter(video => {
        // 搜索筛选（标题、描述、讲师）
        const matchesSearch = !searchQuery || 
                            video.title.toLowerCase().includes(searchQuery) ||
                            video.description.toLowerCase().includes(searchQuery) ||
                            video.instructor.toLowerCase().includes(searchQuery);
        
        const matchesCategory = !selectedCategory || video.category === selectedCategory;
        
        // 难度筛选（多选）
        const matchesDifficulty = selectedDifficulties.length === 0 || 
                                  selectedDifficulties.includes(video.difficulty);
        
        return matchesSearch && matchesCategory && matchesDifficulty;
    });
    
    // 排序
    sortVideos();
    
    renderVideos();
    renderPagination();
    syncLibraryCategoryUI();
}

function sortVideos() {
    switch (currentSort) {
        case 'newest':
            // 按ID降序（ID越大越新）
            filteredVideos.sort((a, b) => b.id - a.id);
            break;
        case 'popularity':
            // 按观看次数降序
            filteredVideos.sort((a, b) => b.views - a.views);
            break;
        case 'duration':
            // 按时长升序
            filteredVideos.sort((a, b) => {
                const durationA = parseDuration(a.duration);
                const durationB = parseDuration(b.duration);
                return durationA - durationB;
            });
            break;
    }
}

function parseDuration(duration) {
    // 将时长字符串（如 "12:30"）转换为秒数
    const parts = duration.split(':');
    return parseInt(parts[0]) * 60 + parseInt(parts[1]);
}

function renderVideos() {
    const container = document.getElementById('videosGrid') || document.querySelector('.videos-grid');
    if (!container) return;

    if (!videoData.length) {
        return;
    }
    
    // 计算当前页的视频
    const startIndex = (currentPage - 1) * itemsPerPage;
    const endIndex = startIndex + itemsPerPage;
    const currentVideos = filteredVideos.slice(startIndex, endIndex);
    
    if (currentVideos.length === 0) {
        if (isVideoLibraryPage()) {
            container.innerHTML =
                '<div class="no-results library-no-results">' +
                '<i class="fas fa-film" aria-hidden="true"></i>' +
                '<p class="library-no-results__title">没有找到匹配的视频</p>' +
                '<p class="library-no-results__hint">试试调整分类或搜索关键词</p>' +
                '<div class="library-empty-actions">' +
                '<button type="button" class="hero-button" id="libraryEmptyClear">清除筛选条件</button>' +
                '<a href="/LearningPage" class="hero-button library-no-results__link">返回学习页</a>' +
                '</div></div>';
            const emptyClear = document.getElementById('libraryEmptyClear');
            if (emptyClear) {
                emptyClear.addEventListener('click', function() {
                    searchQuery = '';
                    selectedCategory = '';
                    selectedDifficulties = [];
                    currentSort = 'newest';
                    currentPage = 1;
                    var searchInput = document.getElementById('searchInput');
                    var clearSearchBtn = document.getElementById('clearSearch');
                    if (searchInput) searchInput.value = '';
                    if (clearSearchBtn) clearSearchBtn.classList.add('is-hidden');
                    syncLibraryCategoryUI();
                    filterVideos();
                    updateURL();
                });
            }
        } else {
            container.innerHTML = '<div class="no-results"><p>没有找到匹配的视频</p></div>';
        }
        return;
    }
    
    container.innerHTML = currentVideos.map(video => createVideoCard(video)).join('');
    
    // 添加点击事件
    const videoCards = container.querySelectorAll('.video-card');
    videoCards.forEach((card, index) => {
        card.addEventListener('click', function() {
            navigateToVideoDetail(currentVideos[index].id);
        });
    });
}

function initPagination() {
    const prevButton = document.querySelector('.pagination-prev');
    const nextButton = document.querySelector('.pagination-next');
    
    if (prevButton) {
        prevButton.addEventListener('click', function() {
            if (currentPage > 1) {
                currentPage--;
                renderVideos();
                renderPagination();
                updateURL();
                window.scrollTo({ top: 0, behavior: 'smooth' });
            }
        });
    }
    
    if (nextButton) {
        nextButton.addEventListener('click', function() {
            const totalPages = Math.ceil(filteredVideos.length / itemsPerPage);
            if (currentPage < totalPages) {
                currentPage++;
                renderVideos();
                renderPagination();
                updateURL();
                window.scrollTo({ top: 0, behavior: 'smooth' });
            }
        });
    }
}

function renderPagination() {
    const totalPages = Math.ceil(filteredVideos.length / itemsPerPage);
    const prevButton = document.querySelector('.pagination-prev');
    const nextButton = document.querySelector('.pagination-next');
    const pageNumbers = document.querySelector('.pagination-numbers');
    
    if (prevButton) {
        prevButton.disabled = currentPage === 1;
    }
    
    if (nextButton) {
        nextButton.disabled = currentPage === totalPages || totalPages === 0;
    }
    
    if (pageNumbers) {
        let html = '';
        for (let i = 1; i <= totalPages; i++) {
            html += `<button class="pagination-button ${i === currentPage ? 'active' : ''}" data-page="${i}">${i}</button>`;
        }
        pageNumbers.innerHTML = html;
        
        // 添加页码点击事件
        const pageButtons = pageNumbers.querySelectorAll('.pagination-button');
        pageButtons.forEach(button => {
            button.addEventListener('click', function() {
                currentPage = parseInt(this.dataset.page);
                renderVideos();
                renderPagination();
                updateURL();
                window.scrollTo({ top: 0, behavior: 'smooth' });
            });
        });
    }
}

// ============================================
// 视频详情页功能
// ============================================

function initVideoDetail() {
    // 从URL获取视频ID
    const urlParams = new URLSearchParams(window.location.search);
    const videoId = parseInt(urlParams.get('id'));
    
    if (videoId) {
        const video = videoData.find(v => v.id === videoId);
        if (video) {
            renderVideoDetail(video);
        } else {
            // 如果找不到视频，显示错误信息
            showVideoNotFound();
        }
    } else {
        // 如果没有ID，显示第一个视频
        renderVideoDetail(videoData[0]);
    }
    
}

function renderVideoDetailLegacy(video) {
    // 更新标题
    const titleElement = document.querySelector('.video-detail-title');
    if (titleElement) {
        titleElement.textContent = video.title;
    }
    
    // 更新元数据
    const instructorElement = document.querySelector('.meta-instructor');
    if (instructorElement) {
        instructorElement.innerHTML = `
            <svg fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"></path>
            </svg>
            ${video.instructor}
        `;
    }
    
    const durationElement = document.querySelector('.meta-duration');
    if (durationElement) {
        durationElement.innerHTML = `
            <svg fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"></path>
            </svg>
            ${video.duration}
        `;
    }
    
    const difficultyElement = document.querySelector('.meta-difficulty');
    if (difficultyElement) {
        const difficultyClass = `difficulty-${video.difficulty}`;
        difficultyElement.innerHTML = `
            <svg fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"></path>
            </svg>
            <span class="video-difficulty ${difficultyClass}">${video.difficultyText}</span>
        `;
    }
    
    const viewsElement = document.querySelector('.meta-views');
    if (viewsElement) {
        viewsElement.innerHTML = `
            <svg fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"></path>
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"></path>
            </svg>
            ${formatViews(video.views)} 次观看
        `;
    }
    
    // 更新描述
    const descriptionElement = document.querySelector('.video-description');
    if (descriptionElement) {
        descriptionElement.textContent = video.description;
    }
    
    // 更新动作要点
    const pointsList = document.querySelector('.points-list');
    if (pointsList) {
        pointsList.innerHTML = video.points.map((point, index) => `
            <div class="point-item">
                <span class="point-number">${index + 1}</span>
                <span class="point-text">${point}</span>
            </div>
        `).join('');
    }
    
    // 渲染相关推荐视频
    renderRelatedVideos(video);
}

function renderRelatedVideos(currentVideo) {
    const container = document.querySelector('.related-videos-grid');
    if (!container) return;
    
    // 获取相关视频（排除当前视频）
    const relatedVideos = videoData
        .filter(v => v.id !== currentVideo.id)
        .filter(v => v.category === currentVideo.category || v.difficulty === currentVideo.difficulty)
        .slice(0, 4);
    
    // 如果相关视频不足4个，补充其他视频
    if (relatedVideos.length < 4) {
        const additionalVideos = videoData
            .filter(v => v.id !== currentVideo.id && !relatedVideos.includes(v))
            .slice(0, 4 - relatedVideos.length);
        relatedVideos.push(...additionalVideos);
    }
    
    container.innerHTML = relatedVideos.map(video => createVideoCard(video)).join('');
    
    // 添加点击事件
    const videoCards = container.querySelectorAll('.video-card');
    videoCards.forEach((card, index) => {
        card.addEventListener('click', function() {
            navigateToVideoDetail(relatedVideos[index].id);
        });
    });
}

function initPlayButton() {
    const playButton = document.querySelector('.play-button');
    if (playButton) {
        playButton.addEventListener('click', function() {
            alert('视频播放功能演示：在实际项目中，这里会加载真实的视频播放器。');
        });
    }
}

function showVideoNotFound() {
    const container = document.querySelector('.video-detail-container');
    if (container) {
        container.innerHTML = `
            <div style="text-align: center; padding: 4rem 2rem;">
                <svg style="width: 80px; height: 80px; color: var(--text-light); margin-bottom: 2rem;" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 10l4.553-2.276A1 1 0 0121 8.618v6.764a1 1 0 01-1.447.894L15 14M5 18h8a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v8a2 2 0 002 2z"></path>
                </svg>
                <h2 style="font-size: 2rem; color: var(--text-primary); margin-bottom: 1rem;">视频未找到</h2>
                <p style="color: var(--text-secondary); margin-bottom: 2rem;">抱歉，您要查看的视频不存在或已被删除。</p>
                <a href="/video-library" style="display: inline-block; background: linear-gradient(135deg, var(--primary-color), var(--secondary-color)); color: white; padding: 1rem 2rem; border-radius: 0.5rem; font-weight: 600; transition: all 0.3s ease;">
                    返回视频库
                </a>
            </div>
        `;
    }
}

// ============================================
// URL参数同步功能
// ============================================

function loadFiltersFromURL() {
    const urlParams = new URLSearchParams(window.location.search);
    
    // 读取搜索关键词
    if (urlParams.has('q')) {
        searchQuery = urlParams.get('q').toLowerCase();
    }
    
    if (urlParams.has('category')) {
        selectedCategory = normalizeLibraryCategory(urlParams.get('category'));
    }
    
    // 读取难度筛选
    if (urlParams.has('difficulty')) {
        selectedDifficulties = urlParams.get('difficulty').split(',').filter(d => d);
    }
    
    // 读取排序方式
    if (urlParams.has('sort')) {
        currentSort = urlParams.get('sort') || 'newest';
    }
    
    // 读取页码
    if (urlParams.has('page')) {
        currentPage = parseInt(urlParams.get('page')) || 1;
    }
}

function updateURL() {
    const url = new URL(window.location);
    const params = new URLSearchParams();
    
    // 添加搜索关键词
    if (searchQuery) {
        params.set('q', searchQuery);
    }
    
    if (selectedCategory) {
        params.set('category', selectedCategory);
    }
    
    // 添加难度筛选
    if (selectedDifficulties.length > 0) {
        params.set('difficulty', selectedDifficulties.join(','));
    }
    
    // 添加排序方式
    if (currentSort !== 'newest') {
        params.set('sort', currentSort);
    }
    
    // 添加页码
    if (currentPage > 1) {
        params.set('page', currentPage);
    }
    
    // 更新URL（不刷新页面）
    url.search = params.toString();
    window.history.replaceState({}, '', url);
}

// ============================================
// 辅助函数
// ============================================

function formatViews(views) {
    if (views >= 10000) {
        return (views / 10000).toFixed(1) + '万';
    } else if (views >= 1000) {
        return (views / 1000).toFixed(1) + 'k';
    }
    return views.toString();
}

function navigateToVideoDetail(videoId) {
    window.location.href = `/video-detail?id=${videoId}`;
}

function mountVideoPlayer(video) {
    const wrapper = document.querySelector('.video-player-wrapper');
    if (!wrapper || !video) return;

    const embedUrl = typeof getYoutubeEmbedUrl === 'function' ? getYoutubeEmbedUrl(video) : null;
    const thumb = typeof getVideoThumbnail === 'function' ? getVideoThumbnail(video) : video.thumbnail;

    if (embedUrl) {
        wrapper.innerHTML = `
            <div class="video-player video-player--embed">
                <iframe
                    src="${embedUrl}"
                    title="${video.title}"
                    allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
                    allowfullscreen
                    loading="lazy"
                ></iframe>
            </div>
            <p class="video-source-note">
                <i class="fab fa-youtube"></i>
                ${video.sourceLabel || '在线教学视频'}
                <a href="${getYoutubeWatchUrl(video)}" target="_blank" rel="noopener noreferrer">在 YouTube 打开</a>
            </p>
        `;
        return;
    }

    wrapper.innerHTML = `
        <div class="video-player video-player--placeholder" style="background-image:url('${thumb}')">
            <button type="button" class="play-button" aria-label="播放视频">
                <svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>
            </button>
        </div>
    `;
    const playBtn = wrapper.querySelector('.play-button');
    if (playBtn) {
        playBtn.addEventListener('click', () => {
            alert('该课程暂未配置在线片源，请稍后再试。');
        });
    }
}

// ============================================
// 平滑滚动到锚点
// ============================================

document.querySelectorAll('a[href^="#"]').forEach(anchor => {
    anchor.addEventListener('click', function(e) {
        e.preventDefault();
        const target = document.querySelector(this.getAttribute('href'));
        if (target) {
            const offsetTop = target.offsetTop - 80; // 减去导航栏高度
            window.scrollTo({
                top: offsetTop,
                behavior: 'smooth'
            });
        }
    });
});

// ============================================
// 图片懒加载（可选功能）
// ============================================

if ('IntersectionObserver' in window) {
    const imageObserver = new IntersectionObserver((entries, observer) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                const img = entry.target;
                if (img.dataset.src) {
                    img.src = img.dataset.src;
                    img.removeAttribute('data-src');
                    observer.unobserve(img);
                }
            }
        });
    });
    
    document.querySelectorAll('img[data-src]').forEach(img => {
        imageObserver.observe(img);
    });
}

// ============================================
// 控制台欢迎信息
// ============================================

console.log('%c体操舞蹈教学视频库', 'font-size: 24px; font-weight: bold; color: #6366f1;');
console.log('%c欢迎访问我们的视频教学平台！', 'font-size: 14px; color: #64748b;');

// ============================================
// 用户功能 - localStorage管理
// ============================================

const STORAGE_KEYS = {
    FAVORITES: 'dance_video_favorites',
    HISTORY: 'dance_video_history',
    LEARNED: 'dance_video_learned'
};

// 获取收藏列表
function getFavorites() {
    const favorites = localStorage.getItem(STORAGE_KEYS.FAVORITES);
    return favorites ? JSON.parse(favorites) : [];
}

// 保存收藏列表
function saveFavorites(favorites) {
    localStorage.setItem(STORAGE_KEYS.FAVORITES, JSON.stringify(favorites));
    updateFavoritesCount();
}

// 切换收藏状态
function toggleFavorite(videoId) {
    let favorites = getFavorites();
    const index = favorites.indexOf(videoId);
    
    if (index > -1) {
        favorites.splice(index, 1);
    } else {
        favorites.push(videoId);
    }
    
    saveFavorites(favorites);
    return index === -1; // 返回true表示添加收藏，false表示取消收藏
}

// 检查是否已收藏
function isFavorite(videoId) {
    const favorites = getFavorites();
    return favorites.includes(videoId);
}

// 获取播放历史
function getHistory() {
    const history = localStorage.getItem(STORAGE_KEYS.HISTORY);
    return history ? JSON.parse(history) : [];
}

// 保存播放历史
function saveHistory(history) {
    localStorage.setItem(STORAGE_KEYS.HISTORY, JSON.stringify(history));
}

// 添加到播放历史
function addToHistory(videoId) {
    let history = getHistory();
    
    // 移除已存在的记录（如果有的话）
    history = history.filter(id => id !== videoId);
    
    // 添加到开头
    history.unshift(videoId);
    
    // 只保留最近10个
    if (history.length > 10) {
        history = history.slice(0, 10);
    }
    
    saveHistory(history);
}

// 清除播放历史
function clearHistory() {
    localStorage.removeItem(STORAGE_KEYS.HISTORY);
}

// 获取已学习列表
function getLearnedVideos() {
    const learned = localStorage.getItem(STORAGE_KEYS.LEARNED);
    return learned ? JSON.parse(learned) : [];
}

// 保存已学习列表
function saveLearnedVideos(learned) {
    localStorage.setItem(STORAGE_KEYS.LEARNED, JSON.stringify(learned));
}

// 切换已学习状态
function toggleLearned(videoId) {
    let learned = getLearnedVideos();
    const index = learned.indexOf(videoId);
    
    if (index > -1) {
        learned.splice(index, 1);
    } else {
        learned.push(videoId);
    }
    
    saveLearnedVideos(learned);
    return index === -1;
}

// 检查是否已学习
function isLearned(videoId) {
    const learned = getLearnedVideos();
    return learned.includes(videoId);
}

// 更新导航栏收藏数量
function updateFavoritesCount() {
    const favoritesCount = document.getElementById('favoritesCount');
    if (favoritesCount) {
        const count = getFavorites().length;
        favoritesCount.textContent = count;
        favoritesCount.style.display = count > 0 ? 'flex' : 'none';
    }
}

// ============================================
// 用户功能 - 视频卡片更新
// ============================================

// 更新后的createVideoCard函数，添加收藏按钮
function createVideoCard(video) {
    const difficultyClass = `difficulty-${video.difficulty}`;
    const isFav = isFavorite(video.id);
    const isLearnedVideo = isLearned(video.id);
    
    return `
        <div class="video-card fade-in" data-id="${video.id}">
            <div class="video-thumbnail">
                <img src="${getVideoThumbnail(video)}" alt="${video.title}" loading="lazy">
                <span class="video-play-overlay" aria-hidden="true">
                    <span class="video-play-overlay__icon">
                        <svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>
                    </span>
                </span>
                <span class="video-duration">${video.duration}</span>
                <div class="video-card-actions">
                    <button class="video-action-btn favorite-btn ${isFav ? 'active' : ''}" 
                            data-video-id="${video.id}" 
                            aria-label="${isFav ? '取消收藏' : '添加收藏'}"
                            onclick="event.stopPropagation(); handleFavoriteClick(${video.id}, this);">
                        <svg viewBox="0 0 24 24" fill="${isFav ? '#ef4444' : 'none'}" stroke="currentColor" stroke-width="2">
                            <path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"></path>
                        </svg>
                    </button>
                </div>
            </div>
            <div class="video-content">
                <h3 class="video-title">${video.title}</h3>
                <div class="video-instructor">
                    <svg style="width: 16px; height: 16px;" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"></path>
                    </svg>
                    ${video.instructor}
                </div>
                <div class="video-meta">
                    <span class="video-difficulty ${difficultyClass}">${video.difficultyText}</span>
                    <span class="video-views">${formatViews(video.views)} 观看</span>
                    ${isLearnedVideo ? `
                        <span class="learned-badge">
                            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                                <path d="M9 12l2 2 4-4"></path>
                                <circle cx="12" cy="12" r="10"></circle>
                            </svg>
                            已学习
                        </span>
                    ` : ''}
                </div>
            </div>
        </div>
    `;
}

// 处理收藏按钮点击
function handleFavoriteClick(videoId, button) {
    const isAdded = toggleFavorite(videoId);
    
    if (isAdded) {
        button.classList.add('active');
        button.setAttribute('aria-label', '取消收藏');
        button.querySelector('svg').setAttribute('fill', '#ef4444');
    } else {
        button.classList.remove('active');
        button.setAttribute('aria-label', '添加收藏');
        button.querySelector('svg').setAttribute('fill', 'none');
    }
}

// ============================================
// 用户功能 - 视频详情页更新
// ============================================

function renderVideoDetail(video) {
    mountVideoPlayer(video);

    const titleElement = document.querySelector('.video-detail-title');
    if (titleElement) {
        titleElement.textContent = video.title;
    }

    const categoryElement = document.querySelector('.meta-category');
    if (categoryElement) {
        categoryElement.innerHTML = `
            <svg fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 7h.01M7 3h5c.512 0 1.024.195 1.414.586l7 7a2 2 0 010 2.828l-7 7a2 2 0 01-2.828 0l-7-7A1.994 1.994 0 013 12V7a4 4 0 014-4z"></path>
            </svg>
            ${video.category}
        `;
    }
    
    const instructorElement = document.querySelector('.meta-instructor');
    if (instructorElement) {
        instructorElement.innerHTML = `
            <svg fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"></path>
            </svg>
            ${video.instructor}
        `;
    }
    
    const durationElement = document.querySelector('.meta-duration');
    if (durationElement) {
        durationElement.innerHTML = `
            <svg fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"></path>
            </svg>
            ${video.duration}
        `;
    }
    
    const difficultyElement = document.querySelector('.meta-difficulty');
    if (difficultyElement) {
        const difficultyClass = `difficulty-${video.difficulty}`;
        difficultyElement.innerHTML = `
            <svg fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"></path>
            </svg>
            <span class="video-difficulty ${difficultyClass}">${video.difficultyText}</span>
        `;
    }
    
    const viewsElement = document.querySelector('.meta-views');
    if (viewsElement) {
        viewsElement.innerHTML = `
            <svg fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"></path>
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"></path>
            </svg>
            ${formatViews(video.views)} 次观看
        `;
    }
    
    // 更新描述
    const descriptionElement = document.querySelector('.video-description');
    if (descriptionElement) {
        descriptionElement.textContent = video.description;
    }
    
    // 更新动作要点
    const pointsList = document.querySelector('.points-list');
    if (pointsList) {
        pointsList.innerHTML = video.points.map((point, index) => `
            <div class="point-item">
                <span class="point-number">${index + 1}</span>
                <span class="point-text">${point}</span>
            </div>
        `).join('');
    }
    
    // 添加用户功能按钮
    addUserActionButtons(video);
    
    // 渲染相关推荐视频
    renderRelatedVideos(video);
    
    // 添加到播放历史
    addToHistory(video.id);
}

// 添加用户操作按钮（收藏、已学习）
function addUserActionButtons(video) {
    const videoInfoSection = document.querySelector('.video-info-section');
    if (!videoInfoSection) return;
    
    const isFav = isFavorite(video.id);
    const isLearnedVideo = isLearned(video.id);
    
    // 检查是否已存在操作按钮区域
    let actionsContainer = document.querySelector('.video-detail-actions');
    if (!actionsContainer) {
        actionsContainer = document.createElement('div');
        actionsContainer.className = 'video-detail-actions';
        videoInfoSection.appendChild(actionsContainer);
    }
    
    actionsContainer.innerHTML = `
        <button class="detail-action-btn favorite-btn ${isFav ? 'active' : ''}" 
                data-video-id="${video.id}"
                onclick="handleDetailFavoriteClick(${video.id}, this);">
            <svg viewBox="0 0 24 24" fill="${isFav ? 'currentColor' : 'none'}" stroke="currentColor" stroke-width="2">
                <path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"></path>
            </svg>
            ${isFav ? '已收藏' : '收藏'}
        </button>
        <button class="detail-action-btn learned-btn ${isLearnedVideo ? 'active' : ''}" 
                data-video-id="${video.id}"
                onclick="handleLearnedClick(${video.id}, this);">
            <svg viewBox="0 0 24 24" fill="${isLearnedVideo ? 'currentColor' : 'none'}" stroke="currentColor" stroke-width="2">
                <path d="M9 12l2 2 4-4"></path>
                <circle cx="12" cy="12" r="10"></circle>
            </svg>
            ${isLearnedVideo ? '已学习' : '标记为已学习'}
        </button>
        <a class="detail-action-btn detail-action-btn--primary" href="/video-upload">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M14.752 11.168l-3.197-2.132A1 1 0 0010 9.87v4.263a1 1 0 001.555.832l3.197-2.132a1 1 0 000-1.664z"></path>
                <path d="M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path>
            </svg>
            对照此动作练习
        </a>
    `;
}

// 处理详情页收藏按钮点击
function handleDetailFavoriteClick(videoId, button) {
    const isAdded = toggleFavorite(videoId);
    
    if (isAdded) {
        button.classList.add('active');
        button.innerHTML = `
            <svg viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="2">
                <path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"></path>
            </svg>
            已收藏
        `;
    } else {
        button.classList.remove('active');
        button.innerHTML = `
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"></path>
            </svg>
            收藏
        `;
    }
}

// 处理已学习按钮点击
function handleLearnedClick(videoId, button) {
    const isAdded = toggleLearned(videoId);
    
    if (isAdded) {
        button.classList.add('active');
        button.innerHTML = `
            <svg viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="2">
                <path d="M9 12l2 2 4-4"></path>
                <circle cx="12" cy="12" r="10"></circle>
            </svg>
            已学习
        `;
    } else {
        button.classList.remove('active');
        button.innerHTML = `
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M9 12l2 2 4-4"></path>
                <circle cx="12" cy="12" r="10"></circle>
            </svg>
            标记为已学习
        `;
    }
}

// ============================================
// 用户功能 - 个人中心页面
// ============================================

function initUserCenter() {
    updateFavoritesCount();
    renderProgressReport();
    renderHistory();
    renderFavorites();
    initClearHistoryButton();
}

// 渲染学习进度报告
function renderProgressReport() {
    const learned = getLearnedVideos();
    const favorites = getFavorites();
    
    // 更新摘要卡片
    const totalLearned = document.getElementById('totalLearned');
    if (totalLearned) {
        totalLearned.textContent = learned.length;
    }
    
    const totalFavorites = document.getElementById('totalFavorites');
    if (totalFavorites) {
        totalFavorites.textContent = favorites.length;
    }
    
    const totalProgress = document.getElementById('totalProgress');
    if (totalProgress) {
        const progress = Math.round((learned.length / videoData.length) * 100);
        totalProgress.textContent = progress + '%';
    }
    
    // 渲染分类进度
    const categoryProgressList = document.getElementById('categoryProgressList');
    if (!categoryProgressList) return;
    
    const categories = ['基础动作', '舞蹈组合', '技巧训练', '表演展示'];
    
    categoryProgressList.innerHTML = categories.map(category => {
        const categoryVideos = videoData.filter(v => v.category === category);
        const categoryLearned = categoryVideos.filter(v => learned.includes(v.id)).length;
        const progress = categoryVideos.length > 0 
            ? Math.round((categoryLearned / categoryVideos.length) * 100) 
            : 0;
        
        return `
            <div class="category-progress-item">
                <div class="category-progress-header">
                    <span class="category-progress-name">${category}</span>
                    <span class="category-progress-text">${categoryLearned}/${categoryVideos.length} (${progress}%)</span>
                </div>
                <div class="category-progress-bar">
                    <div class="category-progress-fill" style="width: ${progress}%"></div>
                </div>
            </div>
        `;
    }).join('');
}

// 渲染播放历史
function renderHistory() {
    const container = document.getElementById('historyVideosGrid');
    if (!container) return;
    
    const history = getHistory();
    
    if (history.length === 0) {
        container.innerHTML = `
            <div class="empty-state" id="historyEmptyState">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"></path>
                </svg>
                <p>暂无播放历史</p>
            </div>
        `;
        return;
    }
    
    const historyVideos = history
        .map(id => videoData.find(v => v.id === id))
        .filter(v => v !== undefined);
    
    container.innerHTML = historyVideos.map(video => createVideoCard(video)).join('');
    
    // 添加点击事件
    const videoCards = container.querySelectorAll('.video-card');
    videoCards.forEach((card, index) => {
        card.addEventListener('click', function() {
            navigateToVideoDetail(historyVideos[index].id);
        });
    });
}

// 渲染收藏视频
function renderFavorites() {
    const container = document.getElementById('favoritesVideosGrid');
    if (!container) return;
    
    const favorites = getFavorites();
    
    if (favorites.length === 0) {
        container.innerHTML = `
            <div class="empty-state" id="favoritesEmptyState">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"></path>
                </svg>
                <p>暂无收藏视频</p>
            </div>
        `;
        return;
    }
    
    const favoriteVideos = favorites
        .map(id => videoData.find(v => v.id === id))
        .filter(v => v !== undefined);
    
    container.innerHTML = favoriteVideos.map(video => createVideoCard(video)).join('');
    
    // 添加点击事件
    const videoCards = container.querySelectorAll('.video-card');
    videoCards.forEach((card, index) => {
        card.addEventListener('click', function() {
            navigateToVideoDetail(favoriteVideos[index].id);
        });
    });
}

// 初始化清除历史按钮
function initClearHistoryButton() {
    const clearButton = document.getElementById('clearHistoryBtn');
    if (clearButton) {
        clearButton.addEventListener('click', function() {
            if (confirm('确定要清除所有播放历史吗？')) {
                clearHistory();
                renderHistory();
            }
        });
    }
}

// ============================================
// 更新DOM加载事件处理
// ============================================

// 修改原有的DOMContentLoaded事件监听器
document.addEventListener('DOMContentLoaded', function() {
    initNavbar();
    initMobileMenu();
    updateFavoritesCount();

    if (isUserCenterPage()) {
        initUserCenter();
    } else if (isVideoLibraryPage()) {
        initVideoLibrary();
    } else if (isVideoDetailPage()) {
        initVideoDetail();
    } else {
        initHomePage();
    }
});
